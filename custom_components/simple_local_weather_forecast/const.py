"""Constants for Simple Local Weather Forecast."""

from __future__ import annotations

DOMAIN = "simple_local_weather_forecast"
PLATFORMS = ["weather", "sensor", "binary_sensor"]

# Configuration keys
CONF_NAME = "name"
CONF_PRESSURE_ENTITY = "pressure_entity"
CONF_PRESSURE_TYPE = "pressure_type"
CONF_TEMPERATURE_ENTITY = "temperature_entity"
CONF_HUMIDITY_ENTITY = "humidity_entity"
CONF_WIND_SPEED_ENTITY = "wind_speed_entity"
CONF_WIND_BEARING_ENTITY = "wind_bearing_entity"
CONF_RAIN_ENTITY = "rain_entity"
CONF_ILLUMINANCE_ENTITY = "illuminance_entity"
CONF_UV_ENTITY = "uv_entity"

# Options / calibration keys
CONF_FORECAST_ENGINE = "forecast_engine"
CONF_ELEVATION = "elevation"
CONF_PRESSURE_MIN = "pressure_min"
CONF_PRESSURE_MAX = "pressure_max"
CONF_LUX_SUNNY_THRESHOLD = "lux_sunny_threshold"
CONF_STORM_DROP_THRESHOLD = "storm_drop_threshold"

# Pressure type values
PRESSURE_TYPE_ABSOLUTE = "absolute"
PRESSURE_TYPE_RELATIVE = "relative"
PRESSURE_TYPES = [PRESSURE_TYPE_ABSOLUTE, PRESSURE_TYPE_RELATIVE]

# Forecast engine selection
ENGINE_AUTO = "auto"
ENGINE_ZAMBRETTI = "zambretti"
ENGINE_SAGER = "sager"
FORECAST_ENGINES = [ENGINE_AUTO, ENGINE_ZAMBRETTI, ENGINE_SAGER]

# Defaults
DEFAULT_NAME = "Local Weather"
DEFAULT_PRESSURE_TYPE = PRESSURE_TYPE_ABSOLUTE
DEFAULT_FORECAST_ENGINE = ENGINE_AUTO
DEFAULT_PRESSURE_MIN = 950.0
DEFAULT_PRESSURE_MAX = 1050.0
DEFAULT_LUX_SUNNY_THRESHOLD = 25000.0
DEFAULT_STORM_DROP_THRESHOLD = 3.0  # hPa drop in 3h

# Update & history settings
UPDATE_INTERVAL_SECONDS = 300  # 5 minutes fallback polling
HISTORY_WINDOW_SECONDS = 3 * 3600  # 3 hours for barometric trend
HISTORY_RETENTION_SECONDS = 4 * 3600  # Keep 4 hours in memory/storage
MIN_TREND_SPAN_SECONDS = 30 * 60  # Minimum 30 min span to estimate trend
STORAGE_VERSION = 1
STORAGE_SAVE_INTERVAL_SECONDS = 600  # Persist every 10 minutes

# Barometric trend states
TREND_RISING_RAPIDLY = "rising_rapidly"
TREND_RISING = "rising"
TREND_STEADY = "steady"
TREND_FALLING = "falling"
TREND_FALLING_RAPIDLY = "falling_rapidly"

TREND_STATES = [
    TREND_RISING_RAPIDLY,
    TREND_RISING,
    TREND_STEADY,
    TREND_FALLING,
    TREND_FALLING_RAPIDLY,
]

# Thermal comfort levels
COMFORT_FREEZING = "freezing"
COMFORT_COLD = "cold"
COMFORT_COOL = "cool"
COMFORT_COMFORTABLE = "comfortable"
COMFORT_WARM = "warm"
COMFORT_HOT = "hot"
COMFORT_EXTREME_HEAT = "extreme_heat"

COMFORT_LEVELS = [
    COMFORT_FREEZING,
    COMFORT_COLD,
    COMFORT_COOL,
    COMFORT_COMFORTABLE,
    COMFORT_WARM,
    COMFORT_HOT,
    COMFORT_EXTREME_HEAT,
]
