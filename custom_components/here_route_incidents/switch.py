"""Switches for the on/off options."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HereRouteConfigEntry
from .const import (
    CONF_AUTO_REFRESH,
    CONF_EVENING_ENABLED,
    CONF_INCLUDE_ROADWORKS,
    CONF_MORNING_ENABLED,
    CONF_PLACE_NAMES,
    CONF_WEEKDAYS_ONLY,
    DEFAULT_AUTO_REFRESH,
    DEFAULT_EVENING_ENABLED,
    DEFAULT_INCLUDE_ROADWORKS,
    DEFAULT_MORNING_ENABLED,
    DEFAULT_PLACE_NAMES,
    DEFAULT_WEEKDAYS_ONLY,
)
from .coordinator import HereRouteCoordinator
from .entity import HereOptionEntity


SWITCHES = (
    (CONF_AUTO_REFRESH, DEFAULT_AUTO_REFRESH),
    (CONF_MORNING_ENABLED, DEFAULT_MORNING_ENABLED),
    (CONF_EVENING_ENABLED, DEFAULT_EVENING_ENABLED),
    (CONF_WEEKDAYS_ONLY, DEFAULT_WEEKDAYS_ONLY),
    (CONF_INCLUDE_ROADWORKS, DEFAULT_INCLUDE_ROADWORKS),
    (CONF_PLACE_NAMES, DEFAULT_PLACE_NAMES),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HereRouteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        OptionSwitch(coordinator, key, default) for key, default in SWITCHES
    )


class OptionSwitch(HereOptionEntity, SwitchEntity):
    @property
    def is_on(self) -> bool:
        return bool(self._option_value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._set_option(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._set_option(False)
