"""Numbers for the numeric options."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HereRouteConfigEntry
from .const import (
    CONF_ALTERNATIVES,
    DEFAULT_ALTERNATIVES,
    CONF_DELAY_THRESHOLD,
    CONF_SCAN_INTERVAL_MIN,
    DEFAULT_DELAY_THRESHOLD_MIN,
    DEFAULT_SCAN_INTERVAL_MIN,
)
from .coordinator import HereRouteCoordinator
from .entity import HereOptionEntity


NUMBERS = (
    # key, default, min, max (the alternatives count has no unit)
    (CONF_ALTERNATIVES, DEFAULT_ALTERNATIVES, 0, 2),
    (CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN, 1, 60),
    (CONF_DELAY_THRESHOLD, DEFAULT_DELAY_THRESHOLD_MIN, 1, 120),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HereRouteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        OptionNumber(coordinator, key, default, low, high)
        for key, default, low, high in NUMBERS
    )


class OptionNumber(HereOptionEntity, NumberEntity):
    _attr_mode = NumberMode.BOX
    _attr_native_step = 1

    def __init__(
        self, coordinator: HereRouteCoordinator, key: str, default: int, low: int, high: int
    ) -> None:
        super().__init__(coordinator, key, default)
        self._attr_native_min_value = low
        self._attr_native_max_value = high

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self._option_key == CONF_ALTERNATIVES:
            return None
        return UnitOfTime.MINUTES

    @property
    def native_value(self) -> float:
        return float(self._option_value)

    async def async_set_native_value(self, value: float) -> None:
        self._set_option(int(value))
