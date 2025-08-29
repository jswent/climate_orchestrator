"""Diagnostics sensor entities for Adaptive Climate Orchestrator."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import (
    BINARY_SENSOR_SUFFIX_ACTIVE_CYCLE,
    DOMAIN,
    GLOBAL_SENSOR_ACTIVE_ZONES,
    GLOBAL_SENSOR_HOUSE_MODE,
    SENSOR_SUFFIX_DECISION_REASON,
    SENSOR_SUFFIX_EFFECTIVE_SETPOINT,
    SENSOR_SUFFIX_LOCKOUT_EXPIRES,
    SENSOR_SUFFIX_PRECOND_BIAS,
    SIGNAL_CONTROLLER_UPDATED,
)
from .controller import ClimateOrchestrator
from .models import ControllerState, ZoneConfig, ZoneRuntimeState


def _device_info() -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, DOMAIN)},
        name="Adaptive Climate Orchestrator",
        manufacturer="Open Source",
        model="Climate Orchestrator",
    )


class BaseOrchestratorEntity(CoordinatorEntity):
    def __init__(self, hass: HomeAssistant, orchestrator: ClimateOrchestrator) -> None:
        super().__init__(None)
        self.hass = hass
        self._orchestrator = orchestrator
        self._remove_dispatcher = None

    async def async_added_to_hass(self) -> None:
        self._remove_dispatcher = async_dispatcher_connect(
            self.hass, SIGNAL_CONTROLLER_UPDATED, self._handle_update
        )

    async def async_will_remove_from_hass(self) -> None:
        if self._remove_dispatcher:
            self._remove_dispatcher()
            self._remove_dispatcher = None

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()


class ZoneNumericSensor(BaseOrchestratorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        hass: HomeAssistant,
        orchestrator: ClimateOrchestrator,
        zone_id: str,
        suffix: str,
        name: str,
        device_class: Optional[str] = None,
        unit: Optional[str] = None,
    ) -> None:
        super().__init__(hass, orchestrator)
        self._zone_id = zone_id
        self._attr_unique_id = f"{DOMAIN}_{zone_id}_{suffix}"
        self._attr_name = f"{zone_id} {name}"
        self._attr_device_info = _device_info()
        if device_class == "temperature":
            self._attr_native_unit_of_measurement = hass.config.units.temperature_unit
        elif unit:
            self._attr_native_unit_of_measurement = unit
        if suffix == SENSOR_SUFFIX_LOCKOUT_EXPIRES:
            self._attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> Any:
        zr = self._orchestrator.state.zones.get(self._zone_id)
        if not zr:
            return None
        if self._attr_unique_id.endswith(SENSOR_SUFFIX_EFFECTIVE_SETPOINT):
            return zr.effective_setpoint
        if self._attr_unique_id.endswith(SENSOR_SUFFIX_PRECOND_BIAS):
            return zr.preconditioning_bias
        if self._attr_unique_id.endswith(SENSOR_SUFFIX_LOCKOUT_EXPIRES):
            return zr.lockout_expires
        return None


class ZoneTextSensor(BaseOrchestratorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        hass: HomeAssistant,
        orchestrator: ClimateOrchestrator,
        zone_id: str,
    ) -> None:
        super().__init__(hass, orchestrator)
        self._zone_id = zone_id
        self._attr_unique_id = f"{DOMAIN}_{zone_id}_{SENSOR_SUFFIX_DECISION_REASON}"
        self._attr_name = f"{zone_id} Decision Reason"
        self._attr_device_info = _device_info()

    @property
    def native_value(self) -> Any:
        zr = self._orchestrator.state.zones.get(self._zone_id)
        return zr.decision_reason if zr else "n/a"


class ActiveCycleBinarySensor(BaseOrchestratorEntity, BinarySensorEntity):
    _attr_has_entity_name = True

    def __init__(
        self, hass: HomeAssistant, orchestrator: ClimateOrchestrator, zone_id: str
    ) -> None:
        super().__init__(hass, orchestrator)
        self._zone_id = zone_id
        self._attr_unique_id = f"{DOMAIN}_{zone_id}_{BINARY_SENSOR_SUFFIX_ACTIVE_CYCLE}"
        self._attr_name = f"{zone_id} Active Cycle"
        self._attr_device_info = _device_info()

    @property
    def is_on(self) -> bool:
        zr = self._orchestrator.state.zones.get(self._zone_id)
        return bool(zr and zr.active_cycle)


class HouseModeSensor(BaseOrchestratorEntity, SensorEntity):
    _attr_name = "House Mode"
    _attr_unique_id = f"{DOMAIN}_{GLOBAL_SENSOR_HOUSE_MODE}"
    _attr_has_entity_name = False
    _attr_device_info = _device_info()

    @property
    def native_value(self) -> Any:
        return self._orchestrator.state.global_runtime.house_mode


class ActiveZonesSensor(BaseOrchestratorEntity, SensorEntity):
    _attr_name = "Active Zones"
    _attr_unique_id = f"{DOMAIN}_{GLOBAL_SENSOR_ACTIVE_ZONES}"
    _attr_has_entity_name = False
    _attr_device_info = _device_info()

    @property
    def native_value(self) -> Any:
        count = 0
        for z_id, zc in self._orchestrator.state.options.zones.items():
            climate = self.hass.states.get(zc.climate_entity_id)
            if not climate:
                continue
            hvac_action = climate.attributes.get("hvac_action")
            if hvac_action in ("heating", "cooling"):
                count += 1
        return count


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities) -> None:
    orchestrator: ClimateOrchestrator = hass.data[DOMAIN][entry.entry_id][
        "orchestrator"
    ]

    entities: list = []
    # Global sensors
    entities.append(HouseModeSensor(hass, orchestrator))
    entities.append(ActiveZonesSensor(hass, orchestrator))

    # Per-zone sensors
    for zone_id in orchestrator.state.options.zones.keys():
        entities.append(
            ZoneNumericSensor(
                hass,
                orchestrator,
                zone_id,
                SENSOR_SUFFIX_EFFECTIVE_SETPOINT,
                "Effective Setpoint",
                device_class="temperature",
            )
        )
        entities.append(
            ZoneNumericSensor(
                hass,
                orchestrator,
                zone_id,
                SENSOR_SUFFIX_PRECOND_BIAS,
                "Preconditioning Bias",
                device_class="temperature",
            )
        )
        entities.append(ZoneTextSensor(hass, orchestrator, zone_id))
        entities.append(
            ZoneNumericSensor(
                hass,
                orchestrator,
                zone_id,
                SENSOR_SUFFIX_LOCKOUT_EXPIRES,
                "Lockout Expires",
            )
        )
    async_add_entities(entities, update_before_add=True)
