"""Time entities for the active window."""

from __future__ import annotations

from datetime import time as dt_time

from homeassistant.components.time import TimeEntity
from homeassistant.util import dt as dt_util
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HereRouteConfigEntry
from .const import (
    CONF_EVENING_FROM,
    CONF_EVENING_UNTIL,
    CONF_MORNING_FROM,
    CONF_MORNING_UNTIL,
    DEFAULT_EVENING_FROM,
    DEFAULT_EVENING_UNTIL,
    DEFAULT_MORNING_FROM,
    DEFAULT_MORNING_UNTIL,
)
from .coordinator import HereRouteCoordinator
from .entity import HereOptionEntity


TIMES = (
    (CONF_MORNING_FROM, DEFAULT_MORNING_FROM),
    (CONF_MORNING_UNTIL, DEFAULT_MORNING_UNTIL),
    (CONF_EVENING_FROM, DEFAULT_EVENING_FROM),
    (CONF_EVENING_UNTIL, DEFAULT_EVENING_UNTIL),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HereRouteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(OptionTime(coordinator, key, default) for key, default in TIMES)


class OptionTime(HereOptionEntity, TimeEntity):
    @property
    def native_value(self) -> dt_time | None:
        return dt_util.parse_time(str(self._option_value))

    async def async_set_value(self, value: dt_time) -> None:
        self._set_option(value.strftime("%H:%M:%S"))
