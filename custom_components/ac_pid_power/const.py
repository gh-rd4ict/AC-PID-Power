"""Constants for AC PID Power."""
from homeassistant.const import Platform

DOMAIN = "ac_pid_power"
PLATFORMS = [Platform.SENSOR]
CONF_NAME = "name"
CONF_CLIMATE = "climate_entity"
CONF_POWER = "power_entity"
CONF_ROOM_TEMP = "room_temp_entity"
CONF_DEFROST = "defrost_entity"

CONF_BASE_TARGET_POWER = "base_target_power_w"
CONF_MIN_STABLE_POWER = "min_stable_power_w"
CONF_MAX_TARGET_POWER = "max_target_power_w"
CONF_OFF_POWER = "off_power_w"
CONF_POST_DEFROST_SECONDS = "post_defrost_seconds"
CONF_MAX_OFFSET = "max_temperature_offset"

DEFAULT_NAME = "Panasonic huiskamer PID Power"
DEFAULT_TARGET_POWER = 359.0
MIN_STABLE_POWER = 339.0
OFF_POWER = 15.0
MAX_POWER = 2150.0
SCAN_INTERVAL = 30
POST_DEFROST_SECONDS = 240
MAX_OFFSET = 3.0

DEFAULT_OPTIONS = {
    CONF_BASE_TARGET_POWER: DEFAULT_TARGET_POWER,
    CONF_MIN_STABLE_POWER: MIN_STABLE_POWER,
    CONF_MAX_TARGET_POWER: MAX_POWER,
    CONF_OFF_POWER: OFF_POWER,
    CONF_POST_DEFROST_SECONDS: POST_DEFROST_SECONDS,
    CONF_MAX_OFFSET: MAX_OFFSET,
}
