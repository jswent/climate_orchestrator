"""Decision engine and state machine for Adaptive Climate Orchestrator."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, Optional, Tuple

import asyncio
import logging

from homeassistant.core import HomeAssistant, State, callback
from homeassistant.const import UnitOfTemperature
from homeassistant.helpers.event import async_call_later
from homeassistant.util.dt import as_utc, now as dt_now

from .const import (
    DOMAIN,
    HVAC_ACTION_COOLING,
    HVAC_ACTION_HEATING,
    HVAC_ACTION_IDLE,
    HVAC_MODE_COOL,
    HVAC_MODE_HEAT,
    HVAC_MODE_OFF,
    SENSOR_SUFFIX_DECISION_REASON,
    SIGNAL_CONTROLLER_UPDATED,
)
from .models import (
    ControllerState,
    HvacMode,
    HouseMode,
    HourlyForecast,
    Options,
    OverrideState,
    ZoneConfig,
    ZoneRuntimeState,
)
from .util import clamp, choose_schedule_block, get_sun_elevation_norm, safe_float

LOGGER = logging.getLogger(__name__)


class ClimateOrchestrator:
    """Core controller computing per-zone mode and setpoints and commanding climate devices."""

    def __init__(self, hass: HomeAssistant, state: ControllerState) -> None:
        self.hass = hass
        self.state = state
        self._lock = asyncio.Lock()

    # --------- Public API used by coordinator and services ----------

    async def async_step(self) -> None:
        """Run one idempotent control step across all zones."""
        async with self._lock:
            await self._refresh_environment_samples()
            await self._evaluate_all_zones()
        # Notify entities
        self.hass.helpers.dispatcher.async_dispatcher_send(SIGNAL_CONTROLLER_UPDATED)

    async def async_set_global_mode(self, mode: HouseMode) -> None:
        self.state.global_runtime.house_mode = mode
        LOGGER.info("House mode set to %s", mode)

    async def async_set_zone_profile(self, zone_id: str, profile: str) -> None:
        zc = self.state.options.zones.get(zone_id)
        if not zc:
            raise ValueError(f"Unknown zone_id {zone_id}")
        zc.profile = profile
        LOGGER.info("Zone %s profile set to %s", zone_id, profile)

    async def async_set_zone_offset(self, zone_id: str, offset: float) -> None:
        zc = self.state.options.zones.get(zone_id)
        if not zc:
            raise ValueError(f"Unknown zone_id {zone_id}")
        zc.zone_offset = float(offset)
        LOGGER.info("Zone %s offset set to %s", zone_id, offset)

    async def async_set_zone_override(
        self,
        zone_id: str,
        *,
        mode: Optional[HvacMode] = None,
        temperature: Optional[float] = None,
        profile: Optional[str] = None,
        duration: Optional[timedelta] = None,
        hold_until_next_block: bool = False,
    ) -> None:
        zr = self.state.zones.setdefault(zone_id, ZoneRuntimeState())
        expires_at = None
        if duration:
            expires_at = dt_now(timezone.utc) + duration
        zr.override = OverrideState(
            mode=mode,
            temperature=temperature,
            profile=profile,
            expires_at=expires_at,
            hold_until_next_block=hold_until_next_block,
        )
        LOGGER.info(
            "Zone %s override set: %s",
            zone_id,
            asdict(zr.override) if zr.override else {},
        )

    async def async_clear_zone_override(self, zone_id: str) -> None:
        zr = self.state.zones.setdefault(zone_id, ZoneRuntimeState())
        zr.override = None
        LOGGER.info("Zone %s override cleared", zone_id)

    async def async_pause(self, zone_id: Optional[str], duration: Optional[timedelta]):
        until = dt_now(timezone.utc) + (duration or timedelta(minutes=10))
        if zone_id:
            zr = self.state.zones.setdefault(zone_id, ZoneRuntimeState())
            zr.pause_until = until
            LOGGER.info("Paused zone %s until %s", zone_id, until)
        else:
            self.state.global_runtime.pause_until = until
            LOGGER.info("Paused orchestrator globally until %s", until)

    # ---------- Environment sampling & preconditioning sources ----------

    async def _refresh_environment_samples(self) -> None:
        """Refresh environment scalars from states and last forecast set by ForecastCoordinator."""
        self.state.sun_elev_norm = get_sun_elevation_norm(self.hass)
        weather = self.hass.states.get(self.state.options.weather_entity_id)
        if weather:
            temp = weather.attributes.get("temperature")
            self.state.outdoor_now = safe_float(temp, self.state.outdoor_now or 0.0)
            wind = weather.attributes.get("wind_speed")
            self.state.wind_now = safe_float(wind, 0.0)

    # ---------- Decision Engine ----------

    async def _evaluate_all_zones(self) -> None:
        """Compute acts for all zones, honoring concurrency and staggering."""
        now = dt_now(timezone.utc)
        opts = self.state.options
        unit = self.hass.config.units.temperature_unit

        # Collect current active compressors from hvac_action attributes
        active_now = 0
        zone_actions: dict[str, dict[str, Any]] = {}
        for z_id, zc in opts.zones.items():
            climate = self.hass.states.get(zc.climate_entity_id)
            hvac_action = (climate and climate.attributes.get("hvac_action")) or None
            if hvac_action in (HVAC_ACTION_COOLING, HVAC_ACTION_HEATING):
                active_now += 1

        # Evaluate each zone
        for z_id, zc in opts.zones.items():
            zr = self.state.zones.setdefault(z_id, ZoneRuntimeState())
            # Skip paused
            if self._is_paused(zr, now):
                zr.decision_reason = "paused"
                continue

            action = await self._compute_zone_action(z_id, zc, zr, now, unit)
            zone_actions[z_id] = action

        # Concurrency control and staggering
        # Determine candidates wanting to (re)start an active cycle
        start_candidates: list[str] = []
        for z_id, action in zone_actions.items():
            if action["do_set_mode"] or action["do_set_temp"]:
                # If requesting to heat/cool and device currently idle or different mode,
                # treat as potential (re)start.
                climate = self.hass.states.get(
                    self.state.options.zones[z_id].climate_entity_id
                )
                mode_target: Optional[str] = action.get("hvac_mode")
                if climate:
                    current_mode = climate.state
                    hvac_action = climate.attributes.get("hvac_action")
                else:
                    current_mode = None
                    hvac_action = None
                if (
                    mode_target
                    and mode_target in (HVAC_MODE_HEAT, HVAC_MODE_COOL)
                    and (current_mode != mode_target or hvac_action == HVAC_ACTION_IDLE)
                ):
                    start_candidates.append(z_id)

        allowed_slots = max(opts.max_concurrent_active - active_now, 0)
        # Sort candidates by criticality, then earliest last_off_time for fair rotation
        start_candidates.sort(
            key=lambda zid: (
                not opts.zones[zid].critical,
                self.state.zones[zid].last_off_time
                or datetime.min.replace(tzinfo=timezone.utc),
            )
        )

        # Staggering gate: one start per stagger window
        # Determine which candidates are allowed to actually start this tick
        starters: list[str] = []
        next_available = self.state.global_runtime.stagger_next_available
        if allowed_slots > 0:
            for zid in start_candidates:
                if len(starters) >= allowed_slots:
                    break
                zr = self.state.zones[zid]
                if zr.scheduled_start_at and now < zr.scheduled_start_at:
                    # Not yet time
                    continue
                # Global stagger gate
                if next_available and now < next_available:
                    # Defer and schedule refresh
                    continue
                starters.append(zid)
                # Reserve next stagger slot
                self.state.global_runtime.stagger_next_available = now + timedelta(
                    seconds=opts.stagger_seconds
                )
                next_available = self.state.global_runtime.stagger_next_available

        # Schedule refresh if we deferred due to stagger
        if (
            start_candidates
            and self.state.global_runtime.stagger_next_available
            and now < self.state.global_runtime.stagger_next_available
        ):
            delay = (
                self.state.global_runtime.stagger_next_available - now
            ).total_seconds()
            async_call_later(
                self.hass,
                delay + 1,
                lambda _: self.hass.async_create_task(self.async_step()),
            )

        # Apply actions, honoring min on/off timers and concurrency
        active_started = 0
        for z_id, action in zone_actions.items():
            # If candidate but not in starters, mark as concurrency-cap deferred
            if z_id in start_candidates and z_id not in starters:
                zr = self.state.zones[z_id]
                zr.decision_reason = "deferred: concurrency/stagger"
                # schedule gentle refresh within ~stagger window
                continue
            await self._apply_zone_action(z_id, action, now)

    def _is_paused(self, zr: ZoneRuntimeState, now: datetime) -> bool:
        if (
            self.state.global_runtime.pause_until
            and now < self.state.global_runtime.pause_until
        ):
            return True
        if zr.pause_until and now < zr.pause_until:
            return True
        return False

    async def _compute_zone_action(
        self,
        zone_id: str,
        zc: ZoneConfig,
        zr: ZoneRuntimeState,
        now: datetime,
        unit: str,
    ) -> dict[str, Any]:
        """Return an action dict:
        {
           "hvac_mode": "heat"|"cool"|None,
           "setpoint": float|None,
           "do_set_mode": bool,
           "do_set_temp": bool,
           "reason": "string"
        }
        """
        climate_state = self.hass.states.get(zc.climate_entity_id)
        indoor = safe_float(
            climate_state.attributes.get("current_temperature")
            if climate_state
            else None,
            0.0,
        )
        target_high = (
            climate_state.attributes.get("target_temp_high") if climate_state else None
        )
        target_low = (
            climate_state.attributes.get("target_temp_low") if climate_state else None
        )
        min_temp_dev = (
            climate_state.attributes.get("min_temp") if climate_state else None
        )
        max_temp_dev = (
            climate_state.attributes.get("max_temp") if climate_state else None
        )

        block = choose_schedule_block(self.hass.helpers.event.dt_util.as_local(now))

        # Compose setpoint baseline from profile + house mode delta + zone offset
        profile_name = zc.profile
        override = zr.override

        # Handle override expiry/hold
        if override and override.expires_at and now >= override.expires_at:
            if override.hold_until_next_block:
                # Keep until schedule block flips
                current_block = block
                # store marker to clear when flips
                override.expires_at = None
                override.hold_until_next_block = True
            else:
                zr.override = None
                override = None

        # Clear hold_at_next_block if block flipped
        if override and override.hold_until_next_block:
            if block != choose_schedule_block(
                self.hass.helpers.event.dt_util.as_local(zr.last_mode_change or now)
            ):
                # next block reached
                zr.override = None
                override = None

        # Determine desired mode
        desired_mode, mode_reason = self._select_mode(
            zone_id, zc, zr, indoor, block, now, unit
        )

        # Apply override mode if present
        if override and override.mode and override.mode in zc.allowed_modes:
            desired_mode = override.mode
            mode_reason += " + override_mode"

        # Compose base setpoint for desired mode
        base = await self._compose_base_setpoint(zone_id, zc, desired_mode, block, unit)
        # Override temperature or profile if requested
        if override and override.temperature is not None:
            base = override.temperature
        elif override and override.profile:
            prof = self.state.options.profiles.get(override.profile)
            if prof:
                base = prof.get(desired_mode, block)

        # Preconditioning bias only in active mode
        bias = self._compute_preconditioning_bias(desired_mode, unit)
        zr.preconditioning_bias = bias

        # Apply bias (cooling lowers setpoint; heating raises setpoint)
        if desired_mode == HVAC_MODE_COOL:
            effective = base - bias
        else:
            effective = base + bias

        # Clamp to device or zone min/max
        clamp_min = zc.clamp_min if zc.clamp_min is not None else min_temp_dev
        clamp_max = zc.clamp_max if zc.clamp_max is not None else max_temp_dev
        if clamp_min is not None and clamp_max is not None:
            effective = clamp(effective, float(clamp_min), float(clamp_max))

        zr.effective_setpoint = effective

        # Deadband decision: only act if we need to nudge temp beyond deadband edges
        deadband = zc.deadband or self.state.options.deadband_default
        need_cool = indoor >= effective + (deadband / 2.0)
        need_heat = indoor <= effective - (deadband / 2.0)

        # Determine if mode switch allowed (lockout)
        do_set_mode = False
        hvac_mode_target = desired_mode
        now_utc = now
        if desired_mode != zr.last_selected_mode:
            if zr.lockout_expires and now_utc < zr.lockout_expires:
                # Hard threshold crossings can override lockout:
                # - if pushing against the band plus forecast spike
                if (
                    desired_mode == HVAC_MODE_COOL
                    and need_cool
                    and self._forecast_heat_spike()
                ):
                    do_set_mode = True
                    mode_reason += " + force_mode_switch:heat_spike"
                elif (
                    desired_mode == HVAC_MODE_HEAT
                    and need_heat
                    and self._forecast_cold_snap()
                ):
                    do_set_mode = True
                    mode_reason += " + force_mode_switch:cold_snap"
                else:
                    hvac_mode_target = zr.last_selected_mode or desired_mode
                    do_set_mode = False
                    mode_reason += " + lockout_active"
            else:
                do_set_mode = True

        # Min runtime / off-time enforcement
        # Starting new cycle requires min_off to have elapsed
        can_start = self._min_off_elapsed(zr, now_utc)
        if (desired_mode == HVAC_MODE_COOL and need_cool) or (
            desired_mode == HVAC_MODE_HEAT and need_heat
        ):
            if not can_start:
                mode_reason += " + min_off_enforced"
        # Stopping cycle: ensure min_on elapsed unless dramatic overshoot
        can_stop = self._min_on_elapsed(zr, now_utc)
        # We'll still update setpoint gradually; but do not force off prematurely.

        # Decide whether to set temperature
        do_set_temp = False
        if desired_mode == HVAC_MODE_COOL and need_cool:
            if can_start:
                do_set_temp = True
        elif desired_mode == HVAC_MODE_HEAT and need_heat:
            if can_start:
                do_set_temp = True
        else:
            # If not needed, and currently running, allow to continue until min_on satisfied
            do_set_temp = False

        # If shadow mode, don't actuate
        reason = f"{mode_reason}; indoor={indoor:.2f}; eff={effective:.2f}; need={'cool' if need_cool else ('heat' if need_heat else 'none')}"
        zr.decision_reason = reason

        return {
            "hvac_mode": hvac_mode_target,
            "setpoint": effective,
            "do_set_mode": do_set_mode,
            "do_set_temp": do_set_temp,
            "need_heat": need_heat,
            "need_cool": need_cool,
            "reason": reason,
        }

    async def _apply_zone_action(
        self, zone_id: str, action: dict[str, Any], now: datetime
    ) -> None:
        """Apply hvac_mode and temperature changes, guarded and deduplicated."""
        opts = self.state.options
        zc = opts.zones[zone_id]
        zr = self.state.zones[zone_id]
        climate_entity_id = zc.climate_entity_id
        mode = action.get("hvac_mode")
        setpoint = action.get("setpoint")
        do_set_mode = bool(action.get("do_set_mode"))
        do_set_temp = bool(action.get("do_set_temp"))
        shadow = opts.shadow_mode

        climate = self.hass.states.get(climate_entity_id)
        current_mode = climate.state if climate else None
        current_temp = climate.attributes.get("temperature") if climate else None

        async def _call(service: str, data: dict[str, Any]) -> None:
            if shadow:
                LOGGER.info("[SHADOW] Would call %s with %s", service, data)
                return
            await self.hass.services.async_call("climate", service, data, blocking=True)

        # Set hvac mode if requested and needed
        if do_set_mode and mode and mode in zc.allowed_modes and (current_mode != mode):
            await _call(
                "set_hvac_mode", {"entity_id": climate_entity_id, "hvac_mode": mode}
            )
            zr.last_selected_mode = mode
            zr.last_mode_change = now
            lockout_hours = opts.mode_switch_lockout_hours
            zr.lockout_expires = now + timedelta(hours=lockout_hours)
            LOGGER.info(
                "Zone %s hvac_mode -> %s (lockout until %s)",
                zone_id,
                mode,
                zr.lockout_expires,
            )

        # Set temperature if needed and changed enough
        if do_set_temp and setpoint is not None:
            delta = abs((current_temp or 0.0) - setpoint)
            if delta > 0.1:  # avoid churning
                await _call(
                    "set_temperature",
                    {"entity_id": climate_entity_id, "temperature": setpoint},
                )
                LOGGER.info("Zone %s setpoint -> %.2f", zone_id, setpoint)
                # Update cycle markers on start
                hvac_action = climate.attributes.get("hvac_action") if climate else None
                if action.get("need_cool") or action.get("need_heat"):
                    zr.last_on_time = now
                    zr.active_cycle = True

        # If not actively needing heat/cool, we consider cycle idle
        if not (action.get("need_heat") or action.get("need_cool")):
            # If previously active and min_on elapsed, mark off
            if zr.active_cycle and self._min_on_elapsed(zr, now):
                zr.last_off_time = now
                zr.active_cycle = False

    # ---------- Subroutines ----------

    def _min_off_elapsed(self, zr: ZoneRuntimeState, now: datetime) -> bool:
        mins = self.state.options.min_off_minutes
        if not zr.last_off_time:
            return True
        return (now - zr.last_off_time) >= timedelta(minutes=mins)

    def _min_on_elapsed(self, zr: ZoneRuntimeState, now: datetime) -> bool:
        mins = self.state.options.min_on_minutes
        if not zr.last_on_time:
            return True
        return (now - zr.last_on_time) >= timedelta(minutes=mins)

    def _compose_base_setpoint(
        self, zone_id: str, zc: ZoneConfig, mode: HvacMode, block: str, unit: str
    ) -> float:
        prof = self.state.options.profiles.get(zc.profile)
        if not prof:
            # Safe defaults (unit-aware)
            if unit == UnitOfTemperature.CELSIUS:
                prof = self.state.options.profiles.setdefault(
                    zc.profile,
                    # default ~21C heat day / 19C sleep; 24C cool day / 26C sleep
                    type(prof)(
                        heat_day=21.0,
                        heat_sleep=19.0,
                        cool_day=24.0,
                        cool_sleep=26.0,  # type: ignore[arg-type]
                    ),
                )
            else:
                prof = self.state.options.profiles.setdefault(
                    zc.profile,
                    type(prof)(
                        heat_day=70.0,
                        heat_sleep=66.0,
                        cool_day=75.0,
                        cool_sleep=78.0,  # type: ignore[arg-type]
                    ),
                )
        base = prof.get(mode, block)  # type: ignore[call-arg]
        # Apply house mode delta
        delta = self.state.options.house_mode_deltas.get_delta(
            mode, self.state.global_runtime.house_mode
        )
        # Apply zone offset
        return base + delta + zc.zone_offset

    def _select_mode(
        self,
        zone_id: str,
        zc: ZoneConfig,
        zr: ZoneRuntimeState,
        indoor: float,
        block: str,
        now: datetime,
        unit: str,
    ) -> tuple[HvacMode, str]:
        """Mode selector avoiding thermostat auto mode; uses forecasts and lockout."""
        forecast = self.state.last_forecast or []
        horizon_hours = self.state.options.forecast_horizon_hours
        # Extract upcoming temp extremes
        max_future = None
        min_future = None
        count = 0
        for f in forecast:
            try:
                t = float(f.get("temperature"))  # type: ignore[assignment]
            except Exception:  # noqa: BLE001
                continue
            max_future = t if max_future is None else max(max_future, t)
            min_future = t if min_future is None else min(min_future, t)
            count += 1
            if count >= horizon_hours:
                break

        # Heat/cool thresholds around base setpoints roughly at profile baseline
        # Use composed base without bias for thresholds
        base_heat = self._compose_base_setpoint(
            zone_id, zc, HVAC_MODE_HEAT, block, unit
        )
        base_cool = self._compose_base_setpoint(
            zone_id, zc, HVAC_MODE_COOL, block, unit
        )

        cool_threshold = (
            base_cool + 0.0
        )  # forecast max exceeding target is a sign to cool
        heat_threshold = (
            base_heat - 0.0
        )  # forecast min dipping below target is a sign to heat

        reason = "mode:"
        if zr.lockout_expires and now < zr.lockout_expires:
            # Keep current unless hard threshold crossed
            desired = zr.last_selected_mode or HVAC_MODE_COOL
            if (
                desired == HVAC_MODE_HEAT
                and min_future is not None
                and min_future <= heat_threshold
            ):
                desired = HVAC_MODE_HEAT
            elif (
                desired == HVAC_MODE_COOL
                and max_future is not None
                and max_future >= cool_threshold
            ):
                desired = HVAC_MODE_COOL
            reason += f"{desired}(lockout)"
            return desired, reason

        # Shoulder mode prefers current mode unless persistent thresholds
        if self.state.global_runtime.house_mode == "shoulder":
            # Require multiple consecutive hours violating thresholds
            violations_cool = 0
            violations_heat = 0
            for idx, f in enumerate(forecast[: self.state.options.shoulder_bias_hours]):
                t = safe_float(f.get("temperature"))
                if t >= cool_threshold:
                    violations_cool += 1
                if t <= heat_threshold:
                    violations_heat += 1
            if violations_cool >= 3 and HVAC_MODE_COOL in zc.allowed_modes:
                reason += "cool(shoulder-persist)"
                return HVAC_MODE_COOL, reason
            if violations_heat >= 3 and HVAC_MODE_HEAT in zc.allowed_modes:
                reason += "heat(shoulder-persist)"
                return HVAC_MODE_HEAT, reason
            # prefer current mode
            desired = zr.last_selected_mode or HVAC_MODE_COOL
            if desired not in zc.allowed_modes:
                desired = (
                    HVAC_MODE_COOL
                    if HVAC_MODE_COOL in zc.allowed_modes
                    else HVAC_MODE_HEAT
                )
            reason += f"{desired}(shoulder-hold)"
            return desired, reason

        # Non-shoulder: simple heuristic with indoor temp gate
        if (
            max_future is not None
            and max_future >= cool_threshold
            and indoor >= base_cool - 0.5
            and HVAC_MODE_COOL in zc.allowed_modes
        ):
            reason += "cool(rule)"
            return HVAC_MODE_COOL, reason
        if (
            min_future is not None
            and min_future <= heat_threshold
            and indoor <= base_heat + 0.5
            and HVAC_MODE_HEAT in zc.allowed_modes
        ):
            reason += "heat(rule)"
            return HVAC_MODE_HEAT, reason

        # Fallback: prefer last selected
        desired = zr.last_selected_mode or (
            HVAC_MODE_COOL if HVAC_MODE_COOL in zc.allowed_modes else HVAC_MODE_HEAT
        )
        reason += f"{desired}(fallback)"
        return desired, reason

    def _forecast_heat_spike(self) -> bool:
        forecast = self.state.last_forecast or []
        if not forecast:
            return False
        temps = [
            safe_float(f.get("temperature"))
            for f in forecast[: self.state.options.forecast_horizon_hours]
        ]
        if not temps:
            return False
        return (max(temps) - min(temps)) >= 3.0

    def _forecast_cold_snap(self) -> bool:
        return self._forecast_heat_spike()

    def _compute_preconditioning_bias(self, mode: str, unit: str) -> float:
        """Compute feed-forward bias using forecast deltas."""
        forecast = self.state.last_forecast or []
        horizon = self.state.options.forecast_horizon_hours
        outdoor_now = self.state.outdoor_now or 0.0
        wind = self.state.wind_now or 0.0
        sun = self.state.sun_elev_norm
        k1, k2, k3 = self.state.options.k1, self.state.options.k2, self.state.options.k3

        temps = [safe_float(f.get("temperature")) for f in forecast[:horizon]]
        if not temps:
            return 0.0
        max_f = max(temps)
        min_f = min(temps)

        if mode == HVAC_MODE_COOL:
            # bias = clamp(k1 * (max_future - outdoor_now) + k2 * sun - k3 * wind, 0..precool_cap)
            raw = k1 * (max_f - outdoor_now) + k2 * sun - k3 * wind
            cap = self.state.options.precool_cap
            return clamp(max(0.0, raw), 0.0, cap)
        # Heating
        # bias = clamp(k1 * (outdoor_now - min_future) + k2 * cloudiness_term - k3 * wind, 0..preheat_cap)
        # If cloud coverage not present, approximate with (1 - sun)
        cloud = 1.0 - sun
        raw = k1 * (outdoor_now - min_f) + k2 * cloud - k3 * wind
        cap = self.state.options.preheat_cap
        return clamp(max(0.0, raw), 0.0, cap)
