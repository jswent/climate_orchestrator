"""Diagnostics for Adaptive Climate Orchestrator."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry

from .const import DOMAIN
from .controller import ClimateOrchestrator


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry):
    data = hass.data[DOMAIN][entry.entry_id]
    orch: ClimateOrchestrator = data["orchestrator"]
    state = orch.state
    return {
        "options": {
            "weather_entity_id": state.options.weather_entity_id,
            "forecast_horizon_hours": state.options.forecast_horizon_hours,
            "control_tick_seconds": state.options.control_tick_seconds,
            "deadband_default": state.options.deadband_default,
            "min_on_minutes": state.options.min_on_minutes,
            "min_off_minutes": state.options.min_off_minutes,
            "lockout_hours": state.options.mode_switch_lockout_hours,
            "max_concurrent_active": state.options.max_concurrent_active,
            "stagger_seconds": state.options.stagger_seconds,
            "precool_cap": state.options.precool_cap,
            "preheat_cap": state.options.preheat_cap,
            "k1": state.options.k1,
            "k2": state.options.k2,
            "k3": state.options.k3,
            "shadow_mode": state.options.shadow_mode,
            "profiles": {name: vars(p) for name, p in state.options.profiles.items()},
            "zones": {
                zid: {
                    "name": z.name,
                    "climate_entity_id": z.climate_entity_id,
                    "profile": z.profile,
                    "zone_offset": z.zone_offset,
                    "deadband": z.deadband,
                    "clamp_min": z.clamp_min,
                    "clamp_max": z.clamp_max,
                    "allowed_modes": z.allowed_modes,
                    "critical": z.critical,
                }
                for zid, z in state.options.zones.items()
            },
        },
        "runtime": {
            "house_mode": state.global_runtime.house_mode,
            "zones": {
                zid: {
                    "last_selected_mode": zr.last_selected_mode,
                    "last_mode_change": zr.last_mode_change.isoformat()
                    if zr.last_mode_change
                    else None,
                    "lockout_expires": zr.lockout_expires.isoformat()
                    if zr.lockout_expires
                    else None,
                    "last_on_time": zr.last_on_time.isoformat()
                    if zr.last_on_time
                    else None,
                    "last_off_time": zr.last_off_time.isoformat()
                    if zr.last_off_time
                    else None,
                    "active_cycle": zr.active_cycle,
                    "effective_setpoint": zr.effective_setpoint,
                    "preconditioning_bias": zr.preconditioning_bias,
                    "decision_reason": zr.decision_reason,
                    "override": vars(zr.override) if zr.override else None,
                }
                for zid, zr in state.zones.items()
            },
            "outdoor_now": state.outdoor_now,
            "sun_elev_norm": state.sun_elev_norm,
            "wind_now": state.wind_now,
        },
    }
