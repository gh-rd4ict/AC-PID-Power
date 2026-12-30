"""Sensors provided by AC PID Power."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfTemperature, EntityCategory
from .entity import PowerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        ExternalTemperatureSensor(entry.runtime_data),
        PowerStatusSensor(entry.runtime_data),
    ])


class ExternalTemperatureSensor(PowerEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, controller):
        super().__init__(controller, "external_temperature")

    @property
    def native_value(self):
        return self.controller.output

    @property
    def available(self):
        return self.controller.output is not None


class PowerStatusSensor(PowerEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:flash"

    def __init__(self, controller):
        super().__init__(controller, "power_status")

    @property
    def native_value(self):
        return self.controller.status

    @property
    def extra_state_attributes(self):
        c = self.controller
        return {
            "measured_power_w": c.filtered_power,
            "target_power_w": c.target_power,
            "base_target_power_w": c.base_target_power,
            "minimum_stable_power_w": c.min_stable_power,
            "off_power_w": c.off_power,
            "room_error_k": c.room_error,
            "temperature_offset_c": c.offset,
            "defrost_hold_seconds": round(c.post_defrost_remaining),
            "power_entity": c.cfg.get("power_entity"),
            "climate_entity": c.cfg.get("climate_entity"),
        }
