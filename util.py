"""Utility helpers for Adaptive Climate Orchestrator."""

from __future__ import annotations

from datetime import datetime, timedelta
import re
from typing import Iterable, Optional, Tuple

from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util.dt import as_local

from .const import BLOCK_DAY_START, BLOCK_SLEEP_START


def clamp(value: float, min_value: float, max_value: float) -> float:
    return max(min_value, min(max_value, value))


def sign(x: float) -> int:
    return (x > 0) - (x < 0)


def parse_duration(text: Optional[str]) -> Optional[timedelta]:
    """Parse simple duration strings: '90m', '3h', '1h30m'."""
    if not text:
        return None
    pattern = r"^(?:(?P<hours>\d+)h)?(?:(?P<minutes>\d+)m)?$"
    m = re.match(pattern, text.strip())
    if not m:
        return None
    hours = int(m.group("hours")) if m.group("hours") else 0
    minutes = int(m.group("minutes")) if m.group("minutes") else 0
    return timedelta(hours=hours, minutes=minutes)


def choose_schedule_block(now_local: datetime) -> str:
    """Return 'Day' or 'Sleep' based on local wall clock."""
    hour = now_local.hour
    if BLOCK_DAY_START <= hour < BLOCK_SLEEP_START:
        return "Day"
    return "Sleep"


def temp_delta_to_unit(value_f: float, unit: str) -> float:
    """Convert a delta defined in °F to the configured unit."""
    if unit == UnitOfTemperature.CELSIUS:
        return value_f * 5.0 / 9.0
    return value_f


def get_sun_elevation_norm(hass: HomeAssistant) -> float:
    """Get normalized sun elevation [0..1], roughly mapping -10..80 degrees to 0..1."""
    state: State | None = hass.states.get("sun.sun")
    if not state:
        return 0.0
    elev = float(state.attributes.get("elevation", 0.0))
    # Map [-10, 80] to [0,1]
    return clamp((elev + 10.0) / 90.0, 0.0, 1.0)


def safe_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:  # noqa: BLE001
        return default


def find_climate_entities(hass: HomeAssistant, area_id: str | None = None) -> list[str]:
    """Optionally filter climate.* entities."""
    registry = er.async_get(hass)
    return [
        e.entity_id
        for e in registry.entities.values()
        if e.domain == "climate" and (area_id is None or e.area_id == area_id)
    ]


def as_local_str(dt: datetime | None, hass: HomeAssistant) -> str | None:
    if dt is None:
        return None
    return as_local(dt).isoformat()
