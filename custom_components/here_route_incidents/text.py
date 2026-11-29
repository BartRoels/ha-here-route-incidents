"""Text entity for the preferred route."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HereRouteConfigEntry
from .const import CONF_PREFERRED_ROUTE, DEFAULT_PREFERRED_ROUTE
from .entity import HereOptionEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HereRouteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [OptionText(entry.runtime_data, CONF_PREFERRED_ROUTE, DEFAULT_PREFERRED_ROUTE)]
    )


class OptionText(HereOptionEntity, TextEntity):
    """The roads of your usual route, for example "E40"."""

    _attr_mode = TextMode.TEXT
    _attr_native_min = 0
    _attr_native_max = 60

    @property
    def native_value(self) -> str:
        return str(self._option_value or "")

    async def async_set_value(self, value: str) -> None:
        self._set_option(value.strip())
