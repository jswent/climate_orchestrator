"""Constants for Adaptive Climate Orchestrator."""
from __future__ import annotations

from datetime import timedelta

DOMAIN = "climate_orchestrator"

PLATFORMS = ["sensor", "binary_sensor"]

# Storage
STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.storage"

# House modes
HOUSE_MODES = ["home", "guest", "away", "shoulder"]
DEFAULT_HOUSE_MODE = "home"

# Scheduler blocks (local time)
BLOCK_DAY_START = 7  # 07:00
BLOCK_SLEEP_START = 22  # 22:00

# Defaults (imperial-first; convert for metric at runtime)
CONTROL_TICK_SECONDS_DEFAULT = 300  # 5 minutes
FORECAST_HORIZON_HOURS_DEFAULT = 6
FORECAST_REFRESH_SECONDS_DEFAULT = 900  # 15 minutes

DEADBAND_DEFAULT_F = 1.5  # °F
DEADBAND_DEFAULT_C = 0.8  # °C

MIN_ON_MINUTES_DEFAULT = 10
MIN_OFF_MINUTES_DEFAULT = 7

MODE_SWITCH_LOCKOUT_HOURS_DEFAULT = 18

MAX_CONCURRENT_ACTIVE_DEFAULT = 4
STAGGER_SECONDS_DEFAULT = 45

PRECOOL_CAP_F = 3.0
PREHEAT_CAP_F = 3.0
PRECOOL_CAP_C = 1.7
PREHEAT_CAP_C = 1.7

# Preconditioning coefficients (unit-safe scalars)
K1_DEFAULT = 0.25
K2_DEFAULT = 0.5
K3_DEFAULT = 0.15

# Service names
SERVICE_SET_GLOBAL_MODE = "set_global_mode"
SERVICE_SET_ZONE_PROFILE = "set_zone_profile"
SERVICE_SET_ZONE_OFFSET = "set_zone_offset"
SERVICE_SET_ZONE_OVERRIDE = "set_zone_override"
SERVICE_CLEAR_ZONE_OVERRIDE = "clear_zone_override"
SERVICE_PAUSE = "pause"
SERVICE_GET_STATUS = "get_status"

# Sensors
SENSOR_SUFFIX_EFFECTIVE_SETPOINT = "effective_setpoint"
SENSOR_SUFFIX_PRECOND_BIAS = "preconditioning_bias"
SENSOR_SUFFIX_DECISION_REASON = "hvac_decision_reason"
SENSOR_SUFFIX_LOCKOUT_EXPIRES = "lockout_expires"
BINARY_SENSOR_SUFFIX_ACTIVE_CYCLE = "active_cycle"

GLOBAL_SENSOR_HOUSE_MODE = "house_mode"
GLOBAL_SENSOR_ACTIVE_ZONES = "active_zones"

# Misc
ATTR_TEMPERATURE = "temperature"
ATTR_HVAC_MODE = "hvac_mode"
HVAC_MODE_HEAT = "heat"
HVAC_MODE_COOL = "cool"
HVAC_MODE_OFF = "off"

HVAC_ACTION_COOLING = "cooling"
HVAC_ACTION_HEATING = "heating"
HVAC_ACTION_IDLE = "idle"

# Supported feature bits are not hard-required here; we call generic services guardedly.

# Diagnostics
DIAGNOSTIC_TITLE = "Adaptive Climate Orchestrator Diagnostics"

# Dispatcher signals
SIGNAL_OPTIONS_UPDATED = f"{DOMAIN}_options_updated"
SIGNAL_CONTROLLER_UPDATED = f"{DOMAIN}_controller_updated"

# Time helpers
def minutes(n: int) -> timedelta:
    return timedelta(minutes=n)


def seconds(n: int) -> timedelta:
    return timedelta(seconds=n)


def hours(n: int) -> timedelta:
    return timedelta(hours=n)

