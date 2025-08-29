"""DataUpdateCoordinators for forecast fetching and control loop."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any, Dict, List, Optional

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, SIGNAL_CONTROLLER_UPDATED
from .controller import ClimateOrchestrator, LOGGER
from .models import ControllerState, HourlyForecast, Options
from .util import safe_float

_LOGGER = logging.getLogger(__name__)


class ForecastCoordinator(DataUpdateCoordinator[list[HourlyForecast]]):
    """Fetch hourly weather forecasts via weather.get_forecasts(type=hourly)."""

    def __init__(self, hass: HomeAssistant, controller_state: ControllerState) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_forecast",
            update_interval=timedelta(
                seconds=controller_state.options.forecast_refresh_seconds
            ),
        )
        self._state = controller_state

    async def _async_update_data(self) -> list[HourlyForecast]:
        entity_id = self._state.options.weather_entity_id
        try:
            resp = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": entity_id, "type": "hourly"},
                blocking=True,
                return_response=True,
            )
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"weather.get_forecasts failed: {err}") from err

        forecasts: list[HourlyForecast] = []
        try:
            # Responses may be {'<entity_id>': {'forecast': [ ... ]}}
            if isinstance(resp, dict):
                obj = resp.get(entity_id)
                if isinstance(obj, dict) and "forecast" in obj:
                    forecasts = obj["forecast"]  # type: ignore[assignment]
                elif "forecast" in resp:
                    forecasts = resp["forecast"]  # type: ignore[assignment]
            elif isinstance(resp, list):
                # Service may return list of dicts
                forecasts = resp  # type: ignore[assignment]
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Unexpected forecast response: %s", resp)

        self._state.last_forecast = forecasts
        return forecasts


class ControlCoordinator(DataUpdateCoordinator[None]):
    """Drive the main control loop every N seconds, and when nudged by events."""

    def __init__(self, hass: HomeAssistant, orchestrator: ClimateOrchestrator) -> None:
        super().__init__(
            hass,
            LOGGER,
            name=f"{DOMAIN}_control",
            update_interval=timedelta(
                seconds=orchestrator.state.options.control_tick_seconds
            ),
        )
        self._orchestrator = orchestrator

    async def _async_update_data(self) -> None:
        await self._orchestrator.async_step()

    @callback
    def async_nudge(self) -> None:
        """Nudge the control loop to run soon."""
        self.async_set_updated_data(None)
