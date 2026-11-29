"""Shared base entity for HERE Route Incidents."""

from __future__ import annotations

from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import HereRouteCoordinator


class HereRouteEntity(CoordinatorEntity[HereRouteCoordinator]):
    """Base class: one device per configured route."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HereRouteCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="HERE",
            model="Routing API v8",
            entry_type=DeviceEntryType.SERVICE,
        )


class HereOptionEntity(HereRouteEntity):
    """An entity that shows and edits one option of the config entry."""

    _attr_entity_category = EntityCategory.CONFIG
    _option_key: str
    _option_default: Any

    def __init__(self, coordinator: HereRouteCoordinator, key: str, default: Any) -> None:
        super().__init__(coordinator, key)
        self._option_key = key
        self._option_default = default

    @property
    def available(self) -> bool:
        # Settings stay editable even when the last HERE request failed.
        return True

    @property
    def _option_value(self) -> Any:
        return self.coordinator.config_entry.options.get(
            self._option_key, self._option_default
        )

    def _set_option(self, value: Any) -> None:
        entry = self.coordinator.config_entry
        self.hass.config_entries.async_update_entry(
            entry, options={**entry.options, self._option_key: value}
        )
