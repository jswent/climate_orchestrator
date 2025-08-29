"""Service schemas and handlers for Adaptive Climate Orchestrator."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Optional

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse

from .const import (
    DOMAIN,
    SERVICE_CLEAR_ZONE_OVERRIDE,
    SERVICE_GET_STATUS,
    SERVICE_PAUSE,
    SERVICE_SET_GLOBAL_MODE,
    SERVICE_SET_ZONE_OFFSET,
    SERVICE_SET_ZONE_OVERRIDE,
    SERVICE_SET_ZONE_PROFILE,
)
from .models import HouseMode
from .util import parse_duration


def _schema_zone_id(hass: HomeAssistant) -> vol.Schema:
    return vol.Schema({vol.Required("zone_id"): str})


def _schema_optional_duration() -> vol.Schema:
    return vol.Schema({vol.Optional("duration"): str})


async def async_register_services(hass: HomeAssistant) -> None:
    orch = None

    async def _get():
        # For brevity, grab first entry
        for eid, data in hass.data.get(DOMAIN, {}).items():
            return data["orchestrator"]
        raise vol.Invalid("Orchestrator not initialized")

    async def set_global_mode(call: ServiceCall) -> None:
        nonlocal orch
        orch = orch or await _get()
        mode = call.data.get("mode")
        await orch.async_set_global_mode(mode)

    async def set_zone_profile(call: ServiceCall) -> None:
        nonlocal orch
        orch = orch or await _get()
        await orch.async_set_zone_profile(call.data["zone_id"], call.data["profile"])

    async def set_zone_offset(call: ServiceCall) -> None:
        nonlocal orch
        orch = orch or await _get()
        await orch.async_set_zone_offset(
            call.data["zone_id"], float(call.data["offset"])
        )

    async def set_zone_override(call: ServiceCall) -> None:
        nonlocal orch
        orch = orch or await _get()
        dur = parse_duration(call.data.get("duration"))
        await orch.async_set_zone_override(
            call.data["zone_id"],
            mode=call.data.get("mode"),
            temperature=call.data.get("temperature"),
            profile=call.data.get("profile"),
            duration=dur,
            hold_until_next_block=bool(call.data.get("hold_until_next_block", False)),
        )

    async def clear_zone_override(call: ServiceCall) -> None:
        nonlocal orch
        orch = orch or await _get()
        await orch.async_clear_zone_override(call.data["zone_id"])

    async def pause(call: ServiceCall) -> None:
        nonlocal orch
        orch = orch or await _get()
        dur = parse_duration(call.data.get("duration"))
        await orch.async_pause(call.data.get("zone_id"), dur)

    async def get_status(call: ServiceCall) -> dict[str, Any]:
        nonlocal orch
        orch = orch or await _get()
        state = orch.state
        zone_id = call.data.get("zone_id")
        if zone_id:
            zr = state.zones.get(zone_id)
            zc = state.options.zones.get(zone_id)
            return {
                "zone_id": zone_id,
                "decision_reason": zr.decision_reason if zr else None,
                "effective_setpoint": zr.effective_setpoint if zr else None,
                "preconditioning_bias": zr.preconditioning_bias if zr else 0.0,
                "lockout_expires": zr.lockout_expires.isoformat()
                if zr and zr.lockout_expires
                else None,
                "override": vars(zr.override) if zr and zr.override else None,
                "config": vars(zc) if zc else None,
            }
        else:
            return {
                "house_mode": state.global_runtime.house_mode,
                "zones": {
                    zid: {
                        "effective_setpoint": z.effective_setpoint,
                        "preconditioning_bias": z.preconditioning_bias,
                        "decision_reason": z.decision_reason,
                    }
                    for zid, z in state.zones.items()
                },
            }

    # Schemas
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_GLOBAL_MODE,
        set_global_mode,
        schema=vol.Schema(
            {vol.Required("mode"): vol.In(["home", "guest", "away", "shoulder"])}
        ),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_ZONE_PROFILE,
        set_zone_profile,
        schema=vol.Schema({vol.Required("zone_id"): str, vol.Required("profile"): str}),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_ZONE_OFFSET,
        set_zone_offset,
        schema=vol.Schema(
            {vol.Required("zone_id"): str, vol.Required("offset"): vol.Coerce(float)}
        ),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_ZONE_OVERRIDE,
        set_zone_override,
        schema=vol.Schema(
            {
                vol.Required("zone_id"): str,
                vol.Optional("mode"): vol.In(["heat", "cool"]),
                vol.Optional("temperature"): vol.Coerce(float),
                vol.Optional("profile"): str,
                vol.Optional("duration"): str,
                vol.Optional("hold_until_next_block"): bool,
            }
        ),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_CLEAR_ZONE_OVERRIDE,
        clear_zone_override,
        schema=vol.Schema({vol.Required("zone_id"): str}),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_PAUSE,
        pause,
        schema=vol.Schema(
            {vol.Optional("zone_id"): str, vol.Optional("duration"): str}
        ),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_STATUS,
        get_status,
        schema=vol.Schema({vol.Optional("zone_id"): str}),
        supports_response=SupportsResponse.ONLY
        if hasattr(SupportsResponse, "ONLY")
        else True,
    )
