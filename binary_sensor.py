"""Binary sensor platform for active_cycle flags."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo

from .controller import ClimateOrchestrator
from .sensors import ActiveCycleBinarySensor, _device_info
from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities) -> None:
    orchestrator: ClimateOrchestrator = hass.data[DOMAIN][entry.entry_id][
        "orchestrator"
    ]
    entities = []
    for zone_id in orchestrator.state.options.zones.keys():
        entities.append(ActiveCycleBinarySensor(hass, orchestrator, zone_id))
    async_add_entities(entities, update_before_add=True)
