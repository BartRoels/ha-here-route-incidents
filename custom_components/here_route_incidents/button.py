"""Manual refresh button for HERE Route Incidents."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HereRouteConfigEntry
from .coordinator import HereRouteCoordinator
from .entity import HereRouteEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HereRouteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the refresh button."""
    async_add_entities([RefreshButton(entry.runtime_data)])


class RefreshButton(HereRouteEntity, ButtonEntity):
    """Query HERE right now (one request), also outside the active window."""

    def __init__(self, coordinator: HereRouteCoordinator) -> None:
        super().__init__(coordinator, "refresh")

    @property
    def available(self) -> bool:
        # Stay pressable even when the last request failed.
        return True

    async def async_press(self) -> None:
        await self.coordinator.async_manual_refresh()
