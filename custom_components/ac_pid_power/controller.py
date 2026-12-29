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

from .const import (
    DOMAIN, CONF_CLIMATE, CONF_POWER, CONF_ROOM_TEMP, CONF_DEFROST,
    DEFAULT_OPTIONS, CONF_BASE_TARGET_POWER, CONF_MIN_STABLE_POWER,
    CONF_MAX_TARGET_POWER, CONF_OFF_POWER, CONF_POST_DEFROST_SECONDS,
    CONF_MAX_OFFSET, SCAN_INTERVAL,
)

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
            self.post_defrost_remaining = self.post_defrost_seconds
            self.learn_time = None
            self.status = "defrost"
            self._publish()
            return
        if self.was_defrosting:
            self.was_defrosting = False
            self.post_defrost_remaining = self.post_defrost_seconds
            self.learn_time = None
        if self.post_defrost_remaining > 0:
            self.post_defrost_remaining = max(0, self.post_defrost_remaining - (dt or SCAN_INTERVAL))
            self.status = "post_defrost"
            self._publish()
            return

        self.filtered_power = power if self.filtered_power is None else (
            0.75 * self.filtered_power + 0.25 * power)
        self.room_error = setpoint - room
        self.target_power = min(self.max_target_power, max(self.min_stable_power,
            self.base_target_power + max(0.0, self.room_error) * 260.0))
        if power <= self.off_power:
            self.status = "compressor_standby"
            self.learn_time = None
            self._publish()
            return
        if self.filtered_power < self.min_stable_power:
            self.status = "power_transition"
            self.learn_time = None
            self._publish()
            return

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
        room_direction = 1 if self.room_error > 0.15 else -1 if self.room_error < -0.15 else 0
        if abs(power_error) > 18 and room_direction and self.learn_time is None:
            step = min(0.1, max(0.02, abs(power_error) / self.sensitivity * 0.01))
            direction = room_direction * (-self.response_sign)
            new_offset = min(self.max_offset, max(-self.max_offset, self.offset + direction * step))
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
            "response_sign": self.response_sign,
        }))

    @callback
    def _publish(self):
        async_dispatcher_send(self.hass, self.signal)
