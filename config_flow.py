"""Config and Options Flow for Adaptive Climate Orchestrator."""

from __future__ import annotations

from typing import Any, Dict, Optional

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig

from .const import DOMAIN
from .models import Options, ProfileSetpoints, ZoneConfig, HouseModeDeltas
from .util import temp_delta_to_unit
from homeassistant.const import UnitOfTemperature


def _default_profiles(hass: HomeAssistant) -> dict[str, ProfileSetpoints]:
    unit = hass.config.units.temperature_unit
    if unit == UnitOfTemperature.CELSIUS:
        return {
            "default": ProfileSetpoints(
                heat_day=21.0, heat_sleep=19.0, cool_day=24.0, cool_sleep=26.0
            )
        }
    return {
        "default": ProfileSetpoints(
            heat_day=70.0, heat_sleep=66.0, cool_day=75.0, cool_sleep=78.0
        )
    }


class ClimateOrchestratorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(
                title="Adaptive Climate Orchestrator", data={}, options=user_input
            )

        schema = vol.Schema(
            {
                vol.Required("weather_entity_id"): EntitySelector(
                    EntitySelectorConfig(domain="weather")
                ),
                vol.Optional("forecast_horizon_hours", default=6): vol.Coerce(int),
                vol.Optional("forecast_refresh_seconds", default=900): vol.Coerce(int),
                vol.Optional("control_tick_seconds", default=300): vol.Coerce(int),
                vol.Optional(
                    "deadband_default", default=self._default_deadband()
                ): vol.Coerce(float),
                vol.Optional("min_on_minutes", default=10): vol.Coerce(int),
                vol.Optional("min_off_minutes", default=7): vol.Coerce(int),
                vol.Optional("mode_switch_lockout_hours", default=18): vol.Coerce(int),
                vol.Optional("max_concurrent_active", default=4): vol.Coerce(int),
                vol.Optional("stagger_seconds", default=45): vol.Coerce(int),
                vol.Optional("precool_cap", default=self._default_precap()): vol.Coerce(
                    float
                ),
                vol.Optional("preheat_cap", default=self._default_precap()): vol.Coerce(
                    float
                ),
                vol.Optional("k1", default=0.25): vol.Coerce(float),
                vol.Optional("k2", default=0.5): vol.Coerce(float),
                vol.Optional("k3", default=0.15): vol.Coerce(float),
                vol.Optional("shadow_mode", default=False): bool,
                vol.Optional("profiles"): dict,
                vol.Optional("zones"): dict,
                vol.Optional("house_mode_deltas"): dict,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    def _default_deadband(self) -> float:
        unit = self.hass.config.units.temperature_unit
        return 0.8 if unit == UnitOfTemperature.CELSIUS else 1.5

    def _default_precap(self) -> float:
        unit = self.hass.config.units.temperature_unit
        return 1.7 if unit == UnitOfTemperature.CELSIUS else 3.0

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ClimateOrchestratorOptionsFlow(config_entry)


class ClimateOrchestratorOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, entry: config_entries.ConfigEntry) -> None:
        self.entry = entry

    async def async_step_init(self, user_input=None):
        return await self.async_step_basic(user_input)

    async def async_step_basic(self, user_input=None):
        if user_input is not None:
            # Merge options shallowly
            options = {**self.entry.options, **user_input}
            return self.async_create_entry(title="", data=options)

        schema = vol.Schema(
            {
                vol.Required(
                    "weather_entity_id",
                    default=self.entry.options.get("weather_entity_id"),
                ): EntitySelector(EntitySelectorConfig(domain="weather")),
                vol.Optional(
                    "forecast_horizon_hours",
                    default=self.entry.options.get("forecast_horizon_hours", 6),
                ): vol.Coerce(int),
                vol.Optional(
                    "forecast_refresh_seconds",
                    default=self.entry.options.get("forecast_refresh_seconds", 900),
                ): vol.Coerce(int),
                vol.Optional(
                    "control_tick_seconds",
                    default=self.entry.options.get("control_tick_seconds", 300),
                ): vol.Coerce(int),
                vol.Optional(
                    "deadband_default",
                    default=self.entry.options.get("deadband_default", 1.5),
                ): vol.Coerce(float),
                vol.Optional(
                    "min_on_minutes",
                    default=self.entry.options.get("min_on_minutes", 10),
                ): vol.Coerce(int),
                vol.Optional(
                    "min_off_minutes",
                    default=self.entry.options.get("min_off_minutes", 7),
                ): vol.Coerce(int),
                vol.Optional(
                    "mode_switch_lockout_hours",
                    default=self.entry.options.get("mode_switch_lockout_hours", 18),
                ): vol.Coerce(int),
                vol.Optional(
                    "max_concurrent_active",
                    default=self.entry.options.get("max_concurrent_active", 4),
                ): vol.Coerce(int),
                vol.Optional(
                    "stagger_seconds",
                    default=self.entry.options.get("stagger_seconds", 45),
                ): vol.Coerce(int),
                vol.Optional(
                    "precool_cap", default=self.entry.options.get("precool_cap", 3.0)
                ): vol.Coerce(float),
                vol.Optional(
                    "preheat_cap", default=self.entry.options.get("preheat_cap", 3.0)
                ): vol.Coerce(float),
                vol.Optional(
                    "k1", default=self.entry.options.get("k1", 0.25)
                ): vol.Coerce(float),
                vol.Optional(
                    "k2", default=self.entry.options.get("k2", 0.5)
                ): vol.Coerce(float),
                vol.Optional(
                    "k3", default=self.entry.options.get("k3", 0.15)
                ): vol.Coerce(float),
                vol.Optional(
                    "shadow_mode", default=self.entry.options.get("shadow_mode", False)
                ): bool,
                vol.Optional(
                    "profiles",
                    default=self.entry.options.get("profiles", {}),
                ): dict,
                vol.Optional(
                    "zones",
                    default=self.entry.options.get("zones", {}),
                ): dict,
                vol.Optional(
                    "house_mode_deltas",
                    default=self.entry.options.get("house_mode_deltas", {}),
                ): dict,
            }
        )
        return self.async_show_form(step_id="basic", data_schema=schema)
