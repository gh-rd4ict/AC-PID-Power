"""Base entity for AC PID Power."""
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.core import callback

class PowerEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, controller, key):
        self.controller = controller
        self._attr_unique_id = f"{controller.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = {
            "identifiers": {("ac_pid_power", controller.entry.entry_id)},
            "name": controller.entry.title,
            "manufacturer": "AC PID Power",
        }

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(
            self.hass, self.controller.signal, self._update))

    @callback
    def _update(self):
        self.async_write_ha_state()
