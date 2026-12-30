"""Room-error controller with power-state awareness for heating-only split AC units."""
from __future__ import annotations

import time
from datetime import timedelta

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN, CONF_CLIMATE, CONF_POWER, CONF_ROOM_TEMP, CONF_DEFROST,
    DEFAULT_OPTIONS, CONF_BASE_TARGET_POWER, CONF_MIN_STABLE_POWER,
    CONF_MAX_TARGET_POWER, CONF_OFF_POWER, CONF_POST_DEFROST_SECONDS,
    CONF_MAX_OFFSET, SCAN_INTERVAL,
)

# A modulating compressor can sit a little below its configured minimum.
# Treat readings within this band as valid low-load operation, not startup.
MODULATION_TOLERANCE_W = 40.0
# Convert room error into a bounded virtual-temperature correction.
ROOM_ERROR_GAIN = 0.5
# Limit movement to avoid abrupt changes in the AC's external sensor input.
MAX_OUTPUT_STEP_C = 0.1


def _number(value):
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else None
    except (TypeError, ValueError):
        return None


class PowerController:
    """Adjust virtual external temperature from room error; use power as state feedback."""

    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.cfg = {**entry.data, **DEFAULT_OPTIONS, **entry.options}
        self.signal = f"{DOMAIN}_{entry.entry_id}_update"
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.output = None
        self.base_target_power = float(self.cfg[CONF_BASE_TARGET_POWER])
        self.min_stable_power = float(self.cfg[CONF_MIN_STABLE_POWER])
        self.max_target_power = float(self.cfg[CONF_MAX_TARGET_POWER])
        self.off_power = float(self.cfg[CONF_OFF_POWER])
        self.post_defrost_seconds = float(self.cfg[CONF_POST_DEFROST_SECONDS])
        self.max_offset = float(self.cfg[CONF_MAX_OFFSET])
        self.filtered_power = None
        self.target_power = self.base_target_power
        self.room_error = None
        self.offset = 0.0
        self.status = "starting"
        self.post_defrost_remaining = 0.0
        self.was_defrosting = False
        self.last_tick = None
        self.unsub = None

    async def async_start(self):
        # Do not restore an old virtual temperature: earlier versions could
        # drift far away from the real room temperature.
        await self.store.async_load()
        self.output = None
        self.offset = 0.0
        self.unsub = async_track_time_interval(
            self.hass, self._tick, timedelta(seconds=SCAN_INTERVAL))
        self._tick(dt_util.utcnow())

    async def async_stop(self):
        if self.unsub:
            self.unsub()
            self.unsub = None
        await self.store.async_save({"output": self.output, "offset": self.offset})

    @callback
    def _tick(self, _now):
        cfg = self.cfg
        climate = self.hass.states.get(cfg[CONF_CLIMATE])
        room_state = self.hass.states.get(cfg[CONF_ROOM_TEMP])
        power_state = self.hass.states.get(cfg[CONF_POWER])

        if climate is None or climate.state in ("unknown", "unavailable"):
            self.status = "waiting_for_climate"
            self._publish()
            return
        if climate.state != "heat":
            self.status = "paused_" + climate.state
            self.room_error = None
            # Keep the output sensor available while paused. On a fresh start,
            # initialize it from the measured room temperature without applying
            # any correction; do not change it on later paused ticks.
            if self.output is None and room_state is not None:
                room = _number(room_state.state)
                if room is not None:
                    self.output = round(room, 1)
                    self.offset = 0.0
                    self._save_later()
            self._publish()
            return

        setpoint = _number(climate.attributes.get("temperature"))
        room = _number(room_state.state) if room_state else None
        power = _number(power_state.state) if power_state else None
        if setpoint is None or room is None or power is None:
            self.status = "waiting_for_input"
            self._publish()
            return

        defrost = False
        defrost_id = cfg.get(CONF_DEFROST)
        if defrost_id:
            state = self.hass.states.get(defrost_id)
            if state is not None:
                defrost = state.state.lower() in (
                    "on", "true", "yes", "defrost", "defrosting")
        else:
            defrost = str(climate.attributes.get("hvac_action", "")).lower() in (
                "defrosting", "preheating")

        now = time.monotonic()
        dt = 0 if self.last_tick is None else min(max(now - self.last_tick, 0), 120)
        self.last_tick = now

        if defrost:
            self.was_defrosting = True
            self.post_defrost_remaining = self.post_defrost_seconds
            self.status = "defrost"
            self._publish()
            return
        if self.was_defrosting:
            self.was_defrosting = False
            self.post_defrost_remaining = self.post_defrost_seconds
        if self.post_defrost_remaining > 0:
            self.post_defrost_remaining = max(
                0, self.post_defrost_remaining - (dt or SCAN_INTERVAL))
            self.status = "post_defrost"
            self._publish()
            return

        self.filtered_power = power if self.filtered_power is None else (
            0.75 * self.filtered_power + 0.25 * power)
        self.room_error = setpoint - room
        self.target_power = min(
            self.max_target_power,
            max(self.min_stable_power,
                self.base_target_power + max(0.0, self.room_error) * 260.0),
        )

        # The virtual temperature is anchored to the measured room temperature,
        # never to the setpoint. A cold room lowers the value seen by the AC;
        # a warm room raises it. Clamp the correction and slew-limit each update.
        desired_offset = max(
            -self.max_offset,
            min(self.max_offset, self.room_error * ROOM_ERROR_GAIN),
        )
        desired_output = room - desired_offset
        if self.output is None:
            self.output = round(desired_output, 1)
        else:
            delta = desired_output - self.output
            delta = max(-MAX_OUTPUT_STEP_C, min(MAX_OUTPUT_STEP_C, delta))
            self.output = round(self.output + delta, 1)
        self.offset = round(room - self.output, 1)

        # Power is used to distinguish standby, cycling/transient operation,
        # and genuine low-load modulation. No learning is performed from
        # power spikes or compressor on/off cycles.
        if power <= self.off_power:
            self.status = "compressor_standby"
        elif power >= self.min_stable_power - MODULATION_TOLERANCE_W:
            self.status = (
                "heating_modulating_low"
                if power < self.min_stable_power
                else "heating"
            )
        else:
            self.status = "power_transition"

        self._save_later()
        self._publish()

    def _save_later(self):
        self.hass.async_create_task(self.store.async_save({
            "output": self.output,
            "offset": self.offset,
        }))

    @callback
    def _publish(self):
        async_dispatcher_send(self.hass, self.signal)
