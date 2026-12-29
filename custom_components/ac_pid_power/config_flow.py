"""Config and options flow for AC PID Power."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    DOMAIN, CONF_NAME, CONF_CLIMATE, CONF_POWER, CONF_ROOM_TEMP, CONF_DEFROST,
    DEFAULT_NAME, DEFAULT_OPTIONS, CONF_BASE_TARGET_POWER, CONF_MIN_STABLE_POWER,
    CONF_MAX_TARGET_POWER, CONF_OFF_POWER, CONF_POST_DEFROST_SECONDS, CONF_MAX_OFFSET,
)


def _number_selector(minimum, maximum, step, unit):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=step, mode=selector.NumberSelectorMode.BOX,
        unit_of_measurement=unit,
    ))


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

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Create the options flow; Home Assistant supplies config_entry."""
        return AcPidPowerOptionsFlow()


class AcPidPowerOptionsFlow(config_entries.OptionsFlow):
    """Allow tuning all power controller thresholds from the UI."""

    async def async_step_init(self, user_input=None):
        current = {**DEFAULT_OPTIONS, **self.config_entry.options}
        if user_input is not None:
            if user_input[CONF_OFF_POWER] >= user_input[CONF_MIN_STABLE_POWER]:
                return self.async_show_form(
                    step_id="init", data_schema=self._schema(current),
                    errors={"base": "off_must_be_below_min"},
                )
            if not (user_input[CONF_MIN_STABLE_POWER] <= user_input[CONF_BASE_TARGET_POWER] <= user_input[CONF_MAX_TARGET_POWER]):
                return self.async_show_form(
                    step_id="init", data_schema=self._schema(current),
                    errors={"base": "target_range"},
                )
            if user_input[CONF_MIN_STABLE_POWER] > user_input[CONF_MAX_TARGET_POWER]:
                return self.async_show_form(
                    step_id="init", data_schema=self._schema(current),
                    errors={"base": "min_must_be_below_max"},
                )
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(step_id="init", data_schema=self._schema(current))

    @staticmethod
    def _schema(current):
        return vol.Schema({
            vol.Required(CONF_BASE_TARGET_POWER, default=current[CONF_BASE_TARGET_POWER]):
                _number_selector(50, 2150, 1, "W"),
            vol.Required(CONF_MIN_STABLE_POWER, default=current[CONF_MIN_STABLE_POWER]):
                _number_selector(15, 2150, 1, "W"),
            vol.Required(CONF_MAX_TARGET_POWER, default=current[CONF_MAX_TARGET_POWER]):
                _number_selector(339, 5000, 1, "W"),
            vol.Required(CONF_OFF_POWER, default=current[CONF_OFF_POWER]):
                _number_selector(0, 100, 1, "W"),
            vol.Required(CONF_POST_DEFROST_SECONDS, default=current[CONF_POST_DEFROST_SECONDS]):
                _number_selector(0, 1800, 10, "s"),
            vol.Required(CONF_MAX_OFFSET, default=current[CONF_MAX_OFFSET]):
                _number_selector(0.1, 5, 0.1, "°C"),
        })
}
