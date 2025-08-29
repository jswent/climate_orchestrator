"""Storage helpers for Adaptive Climate Orchestrator."""

from __future__ import annotations

from __future__ import annotations
from dataclasses import asdict
from datetime import datetime
from typing import Any, Dict, Optional

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN, STORAGE_KEY, STORAGE_VERSION
from .models import ControllerState, OverrideState, ZoneRuntimeState, GlobalRuntime


def _dt_to_iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def _dt_from_iso(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    return datetime.fromisoformat(s)


class OrchestratorStore:
    """Wrapper around HA Store to persist controller runtime."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)

    async def async_load(self) -> dict[str, Any] | None:
        return await self._store.async_load()

    async def async_save_state(
        self, zones: dict[str, ZoneRuntimeState], global_runtime: GlobalRuntime
    ) -> None:
        payload: Dict[str, Any] = {
            "zones": {
                z_id: {
                    "last_selected_mode": state.last_selected_mode,
                    "last_mode_change": _dt_to_iso(state.last_mode_change),
                    "lockout_expires": _dt_to_iso(state.lockout_expires),
                    "last_on_time": _dt_to_iso(state.last_on_time),
                    "last_off_time": _dt_to_iso(state.last_off_time),
                    "active_cycle": state.active_cycle,
                    "decision_reason": state.decision_reason,
                    "effective_setpoint": state.effective_setpoint,
                    "preconditioning_bias": state.preconditioning_bias,
                    "pause_until": _dt_to_iso(state.pause_until),
                    "scheduled_start_at": _dt_to_iso(state.scheduled_start_at),
                    "override": {
                        "mode": state.override.mode if state.override else None,
                        "temperature": state.override.temperature
                        if state.override
                        else None,
                        "profile": state.override.profile if state.override else None,
                        "expires_at": _dt_to_iso(
                            state.override.expires_at if state.override else None
                        ),
                        "hold_until_next_block": state.override.hold_until_next_block
                        if state.override
                        else False,
                    },
                }
                for z_id, state in zones.items()
            },
            "global_runtime": {
                "house_mode": global_runtime.house_mode,
                "pause_until": _dt_to_iso(global_runtime.pause_until),
                "stagger_next_available": _dt_to_iso(
                    global_runtime.stagger_next_available
                ),
            },
        }
        await self._store.async_save(payload)

    async def async_restore(self) -> tuple[dict[str, ZoneRuntimeState], GlobalRuntime]:
        data = await self._store.async_load()
        zones: dict[str, ZoneRuntimeState] = {}
        global_runtime = GlobalRuntime()
        if not data:
            return zones, global_runtime
        for z_id, d in data.get("zones", {}).items():
            ov = d.get("override")
            override = None
            if ov:
                override = OverrideState(
                    mode=ov.get("mode"),
                    temperature=ov.get("temperature"),
                    profile=ov.get("profile"),
                    expires_at=_dt_from_iso(ov.get("expires_at")),
                    hold_until_next_block=bool(ov.get("hold_until_next_block", False)),
                )
            zones[z_id] = ZoneRuntimeState(
                last_selected_mode=d.get("last_selected_mode"),
                last_mode_change=_dt_from_iso(d.get("last_mode_change")),
                lockout_expires=_dt_from_iso(d.get("lockout_expires")),
                last_on_time=_dt_from_iso(d.get("last_on_time")),
                last_off_time=_dt_from_iso(d.get("last_off_time")),
                active_cycle=bool(d.get("active_cycle")),
                decision_reason=d.get("decision_reason", "restored"),
                effective_setpoint=d.get("effective_setpoint"),
                preconditioning_bias=float(d.get("preconditioning_bias", 0.0)),
                pause_until=_dt_from_iso(d.get("pause_until")),
                override=override,
                scheduled_start_at=_dt_from_iso(d.get("scheduled_start_at")),
            )
        gr = data.get("global_runtime")
        if gr:
            global_runtime.house_mode = gr.get("house_mode", "home")
            global_runtime.pause_until = _dt_from_iso(gr.get("pause_until"))
            global_runtime.stagger_next_available = _dt_from_iso(
                gr.get("stagger_next_available")
            )


"""Storage helpers for Adaptive Climate Orchestrator."""
from __future__ import annotations

from __future__ import annotations
from dataclasses import asdict
from datetime import datetime
from typing import Any, Dict, Optional

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN, STORAGE_KEY, STORAGE_VERSION
from .models import ControllerState, OverrideState, ZoneRuntimeState, GlobalRuntime


def _dt_to_iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def _dt_from_iso(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    return datetime.fromisoformat(s)


class OrchestratorStore:
    """Wrapper around HA Store to persist controller runtime."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)

    async def async_load(self) -> dict[str, Any] | None:
        return await self._store.async_load()

    async def async_save_state(
        self, zones: dict[str, ZoneRuntimeState], global_runtime: GlobalRuntime
    ) -> None:
        payload: Dict[str, Any] = {
            "zones": {
                z_id: {
                    "last_selected_mode": state.last_selected_mode,
                    "last_mode_change": _dt_to_iso(state.last_mode_change),
                    "lockout_expires": _dt_to_iso(state.lockout_expires),
                    "last_on_time": _dt_to_iso(state.last_on_time),
                    "last_off_time": _dt_to_iso(state.last_off_time),
                    "active_cycle": state.active_cycle,
                    "decision_reason": state.decision_reason,
                    "effective_setpoint": state.effective_setpoint,
                    "preconditioning_bias": state.preconditioning_bias,
                    "pause_until": _dt_to_iso(state.pause_until),
                    "scheduled_start_at": _dt_to_iso(state.scheduled_start_at),
                    "override": {
                        "mode": state.override.mode if state.override else None,
                        "temperature": state.override.temperature
                        if state.override
                        else None,
                        "profile": state.override.profile if state.override else None,
                        "expires_at": _dt_to_iso(
                            state.override.expires_at if state.override else None
                        ),
                        "hold_until_next_block": state.override.hold_until_next_block
                        if state.override
                        else False,
                    },
                }
                for z_id, state in zones.items()
            },
            "global_runtime": {
                "house_mode": global_runtime.house_mode,
                "pause_until": _dt_to_iso(global_runtime.pause_until),
                "stagger_next_available": _dt_to_iso(
                    global_runtime.stagger_next_available
                ),
            },
        }
        await self._store.async_save(payload)

    async def async_restore(self) -> tuple[dict[str, ZoneRuntimeState], GlobalRuntime]:
        data = await self._store.async_load()
        zones: dict[str, ZoneRuntimeState] = {}
        global_runtime = GlobalRuntime()
        if not data:
            return zones, global_runtime
        for z_id, d in data.get("zones", {}).items():
            ov = d.get("override")
            override = None
            if ov:
                override = OverrideState(
                    mode=ov.get("mode"),
                    temperature=ov.get("temperature"),
                    profile=ov.get("profile"),
                    expires_at=_dt_from_iso(ov.get("expires_at")),
                    hold_until_next_block=bool(ov.get("hold_until_next_block", False)),
                )
            zones[z_id] = ZoneRuntimeState(
                last_selected_mode=d.get("last_selected_mode"),
                last_mode_change=_dt_from_iso(d.get("last_mode_change")),
                lockout_expires=_dt_from_iso(d.get("lockout_expires")),
                last_on_time=_dt_from_iso(d.get("last_on_time")),
                last_off_time=_dt_from_iso(d.get("last_off_time")),
                active_cycle=bool(d.get("active_cycle")),
                decision_reason=d.get("decision_reason", "restored"),
                effective_setpoint=d.get("effective_setpoint"),
                preconditioning_bias=float(d.get("preconditioning_bias", 0.0)),
                pause_until=_dt_from_iso(d.get("pause_until")),
                override=override,
                scheduled_start_at=_dt_from_iso(d.get("scheduled_start_at")),
            )
        gr = data.get("global_runtime")
        if gr:
            global_runtime.house_mode = gr.get("house_mode", "home")
            global_runtime.pause_until = _dt_from_iso(gr.get("pause_until"))
            global_runtime.stagger_next_available = _dt_from_iso(
                gr.get("stagger_next_available")
            )
        return zones, global_runtime
        return zones, global_runtime
