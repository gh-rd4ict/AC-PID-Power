"""Conservative power-feedback controller for heating-only split AC units."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (DOMAIN, CONF_CLIMATE, CONF_POWER, CONF_ROOM_TEMP, CONF_DEFROST,
                    DEFAULT_TARGET_POWER, MIN_STABLE_POWER, OFF_POWER, MAX_POWER,
                    SCAN_INTERVAL, POST_DEFROST_SECONDS, MAX_OFFSET)

_LOGGER = logging.getLogger(__name__)


def _number(value):
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else None
    except (TypeError, ValueError):
        return None


class PowerController:
    """Adjust the virtual external temperature using filtered electrical power."""

    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.cfg = {**entry.data, **entry.options}
        self.signal = f"{DOMAIN}_{entry.entry_id}_update"
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.output = None
        self.base_target_power = DEFAULT_TARGET_POWER
        self.filtered_power = None
        self.target_power = DEFAULT_TARGET_POWER
        self.room_error = None
        self.sensitivity = 18.0
        self.response_sign = -1.0
        self.status = "starting"
        self.offset = 0.0
        self.post_defrost_remaining = 0.0
        self.was_defrosting = False
        self.learn_output = None
        self.learn_power = None
        self.learn_time = None
        self.last_tick = None
        self.unsub = None

    async def async_start(self):
        saved = await self.store.async_load() or {}
        self.output = saved.get("output")
        self.offset = float(saved.get("offset", 0.0))
        self.sensitivity = float(saved.get("sensitivity", 18.0))
        self.response_sign = float(saved.get("response_sign", -1.0))
        self.base_target_power = float(saved.get("base_target_power", DEFAULT_TARGET_POWER))
        self.unsub = async_track_time_interval(
            self.hass, self._tick, timedelta(seconds=SCAN_INTERVAL))
        self._tick(dt_util.utcnow())

    async def async_stop(self):
        if self.unsub:
            self.unsub()
            self.unsub = None
        await self.store.async_save({
            "output": self.output, "offset": self.offset,
            "sensitivity": self.sensitivity,
            "response_sign": self.response_sign,
            "base_target_power": self.base_target_power,
        })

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
            # Keep the last output and learned state unchanged outside heating.
            self.status = "paused_" + climate.state
            self.room_error = None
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
                defrost = state.state.lower() in ("on", "true", "yes", "defrost", "defrosting")
        else:
            defrost = str(climate.attributes.get("hvac_action", "")).lower() in ("defrosting", "preheating")
        now = time.monotonic()
        dt = 0 if self.last_tick is None else min(max(now - self.last_tick, 0), 120)
        self.last_tick = now
        if defrost:
            self.was_defrosting = True
            self.post_defrost_remaining = POST_DEFROST_SECONDS
            self.learn_time = None
            self.status = "defrost"
            self._publish()
            return
        if self.was_defrosting:
            self.was_defrosting = False
            self.post_defrost_remaining = POST_DEFROST_SECONDS
            self.learn_time = None
        if self.post_defrost_remaining > 0:
            self.post_defrost_remaining = max(0, self.post_defrost_remaining - (dt or SCAN_INTERVAL))
            self.status = "post_defrost"
            self._publish()
            return

        # Low-pass filter: compressor ramps and short spikes do not drive the loop.
        self.filtered_power = power if self.filtered_power is None else (
            0.75 * self.filtered_power + 0.25 * power)
        self.room_error = setpoint - room
        # 359 W is the initial holding demand. Demand rises with a room heat deficit.
        self.target_power = min(MAX_POWER, max(MIN_STABLE_POWER,
            self.base_target_power + max(0.0, self.room_error) * 260.0))
        if power <= OFF_POWER:
            self.status = "compressor_standby"
            self.learn_time = None
            self._publish()
            return
        if self.filtered_power < MIN_STABLE_POWER:
            self.status = "power_transition"
            self.learn_time = None
            self._publish()
            return

        # Validate a previous small output step only after a 120 s settling window.
        if self.learn_time is not None and now - self.learn_time >= 120:
            output_change = self.output - self.learn_output
            power_change = self.filtered_power - self.learn_power
            if abs(output_change) >= 0.09 and abs(power_change) >= 8:
                observed_signed = power_change / output_change
                self.response_sign = -1.0 if observed_signed < 0 else 1.0
                observed = abs(observed_signed) * 0.1
                self.sensitivity = min(80.0, max(3.0,
                    0.9 * self.sensitivity + 0.1 * observed))
            self.learn_time = None

        if self.output is None:
            self.offset = 0.3
        self.output = round(setpoint - self.offset, 1)
        power_error = self.target_power - self.filtered_power
        # Room error decides correction direction; power error only determines step size.
        # A transient watt fluctuation must not reverse the temperature correction.
        room_direction = 1 if self.room_error > 0.15 else -1 if self.room_error < -0.15 else 0
        if abs(power_error) > 18 and room_direction and self.learn_time is None:
            step = min(0.1, max(0.02, abs(power_error) / self.sensitivity * 0.01))
            direction = room_direction * (-self.response_sign)
            new_offset = min(MAX_OFFSET, max(-MAX_OFFSET, self.offset + direction * step))
            if round(new_offset, 2) != round(self.offset, 2):
                self.learn_output = self.output
                self.learn_power = self.filtered_power
                self.learn_time = now
                self.offset = new_offset
                self.output = round(setpoint - self.offset, 1)
        self.status = "heating"
        self._save_later()
        self._publish()

    def _save_later(self):
        self.hass.async_create_task(self.store.async_save({
            "output": self.output, "offset": self.offset,
            "sensitivity": self.sensitivity,
            "base_target_power": self.base_target_power,
        }))

    @callback
    def _publish(self):
        async_dispatcher_send(self.hass, self.signal)
