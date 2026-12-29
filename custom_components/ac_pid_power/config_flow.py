"""Config flow for AC PID Power."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from .const import (DOMAIN, CONF_NAME, CONF_CLIMATE, CONF_POWER,
                    CONF_ROOM_TEMP, CONF_DEFROST, DEFAULT_NAME)

class AcPidPowerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_CLIMATE])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        schema = vol.Schema({
            vol.Required(CONF_NAME, default=DEFAULT_NAME): selector.TextSelector(),
            vol.Required(CONF_CLIMATE): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="climate")),
            vol.Required(CONF_POWER): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")),
            vol.Required(CONF_ROOM_TEMP): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(CONF_DEFROST): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["binary_sensor", "sensor"])),
        })
        return self.async_show_form(step_id="user", data_schema=schema)
