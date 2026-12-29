"""Constants for AC PID Power."""
from homeassistant.const import Platform

DOMAIN = "ac_pid_power"
PLATFORMS = [Platform.SENSOR]
CONF_NAME = "name"
CONF_CLIMATE = "climate_entity"
CONF_POWER = "power_entity"
CONF_ROOM_TEMP = "room_temp_entity"
CONF_DEFROST = "defrost_entity"
DEFAULT_NAME = "Panasonic huiskamer PID Power"
DEFAULT_TARGET_POWER = 359.0
MIN_STABLE_POWER = 339.0
OFF_POWER = 15.0
MAX_POWER = 2150.0
SCAN_INTERVAL = 30
POST_DEFROST_SECONDS = 240
MAX_OFFSET = 3.0
