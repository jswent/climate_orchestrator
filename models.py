"""Typed models for Adaptive Climate Orchestrator."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, TypedDict

HouseMode = Literal["home", "guest", "away", "shoulder"]
HvacMode = Literal["heat", "cool"]
ScheduleBlock = Literal["Day", "Sleep", "Night"]


class HourlyForecast(TypedDict, total=False):
    datetime: str  # ISO8601
    temperature: float  # native unit (HA native temp unit)
    wind_speed: float
    cloud_coverage: float  # 0..100
    precipitation_probability: float


@dataclass
class ProfileSetpoints:
    """Per-mode setpoints for Day/Sleep schedule blocks."""

    heat_day: float
    heat_sleep: float
    cool_day: float
    cool_sleep: float

    def get(self, mode: HvacMode, block: ScheduleBlock) -> float:
        if block == "Night":
            block = "Sleep"
        if mode == "heat":
            return self.heat_day if block == "Day" else self.heat_sleep
        return self.cool_day if block == "Day" else self.cool_sleep


@dataclass
class ZoneConfig:
    """Per-zone configuration mapping to an existing climate entity."""

    zone_id: str
    name: str
    climate_entity_id: str
    profile: str = "default"
    zone_offset: float = 0.0
    deadband: Optional[float] = None
    clamp_min: Optional[float] = None
    clamp_max: Optional[float] = None
    allowed_modes: List[HvacMode] = field(default_factory=lambda: ["heat", "cool"])
    critical: bool = False
    fan_policy: str = "auto"


@dataclass
class HouseModeDeltas:
    heat_guest: float = 0.0
    cool_guest: float = 0.0
    heat_away: float = -4.0  # °F default; convert if metric
    cool_away: float = 4.0
    heat_shoulder: float = 0.0
    cool_shoulder: float = 0.0

    def get_delta(self, mode: HvacMode, house_mode: HouseMode) -> float:
        if house_mode == "guest":
            return self.heat_guest if mode == "heat" else self.cool_guest
        if house_mode == "away":
            return self.heat_away if mode == "heat" else self.cool_away
        if house_mode == "shoulder":
            return self.heat_shoulder if mode == "heat" else self.cool_shoulder
        return 0.0


@dataclass
class Options:
    """Integration options (persisted via ConfigEntry options)."""

    weather_entity_id: str
    forecast_horizon_hours: int = 6
    forecast_refresh_seconds: int = 900
    control_tick_seconds: int = 300
    deadband_default: float = 1.5
    min_on_minutes: int = 10
    min_off_minutes: int = 7
    mode_switch_lockout_hours: int = 18
    max_concurrent_active: int = 4
    stagger_seconds: int = 45
    precool_cap: float = 3.0
    preheat_cap: float = 3.0
    k1: float = 0.25
    k2: float = 0.5
    k3: float = 0.15
    shoulder_bias_hours: int = 3
    shadow_mode: bool = False

    # Profiles by name
    profiles: Dict[str, ProfileSetpoints] = field(default_factory=dict)

    # House mode deltas
    house_mode_deltas: HouseModeDeltas = field(default_factory=HouseModeDeltas)

    # Zone map
    zones: Dict[str, ZoneConfig] = field(default_factory=dict)


@dataclass
class OverrideState:
    """Per-zone, user override with TTL."""

    mode: Optional[HvacMode] = None
    temperature: Optional[float] = None
    profile: Optional[str] = None
    expires_at: Optional[datetime] = None
    hold_until_next_block: bool = False


@dataclass
class ZoneRuntimeState:
    last_selected_mode: Optional[HvacMode] = None
    last_mode_change: Optional[datetime] = None
    lockout_expires: Optional[datetime] = None
    last_on_time: Optional[datetime] = None
    last_off_time: Optional[datetime] = None
    active_cycle: bool = False
    decision_reason: str = "init"
    effective_setpoint: Optional[float] = None
    preconditioning_bias: float = 0.0
    pause_until: Optional[datetime] = None
    override: Optional[OverrideState] = None
    scheduled_start_at: Optional[datetime] = None


@dataclass
class GlobalRuntime:
    house_mode: HouseMode = "home"
    pause_until: Optional[datetime] = None
    stagger_next_available: Optional[datetime] = None


@dataclass
class ControllerState:
    options: Options
    zones: Dict[str, ZoneRuntimeState] = field(default_factory=dict)
    global_runtime: GlobalRuntime = field(default_factory=GlobalRuntime)
    # Debug/diagnostic snapshots
    last_forecast: list[HourlyForecast] | None = None
    outdoor_now: Optional[float] = None
    sun_elev_norm: float = 0.0
    wind_now: float = 0.0
