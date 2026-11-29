"""Sensors for HERE Route Incidents."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfLength, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import HereRouteConfigEntry
from .const import SEVERITY_OPTIONS
from .coordinator import HereRouteCoordinator, HereRouteData
from .entity import HereRouteEntity


@dataclass(frozen=True, kw_only=True)
class HereSensorDescription(SensorEntityDescription):
    """Sensor description with a value function."""

    value_fn: Callable[[HereRouteData], StateType | datetime]


SENSORS: tuple[HereSensorDescription, ...] = (
    HereSensorDescription(
        key="incident_count",
        translation_key="incident_count",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.incidents),
    ),
    HereSensorDescription(
        key="roadworks_count",
        translation_key="roadworks_count",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.roadworks),
    ),
    HereSensorDescription(
        key="travel_time",
        translation_key="travel_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.route.duration_min,
    ),
    HereSensorDescription(
        key="distance",
        translation_key="distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda data: data.route.length_km,
    ),
    HereSensorDescription(
        key="delay",
        translation_key="delay",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.route.delay_min,
    ),
    HereSensorDescription(
        key="severity",
        translation_key="severity",
        device_class=SensorDeviceClass.ENUM,
        options=SEVERITY_OPTIONS,
        value_fn=lambda data: data.severity,
    ),
    HereSensorDescription(
        key="last_update",
        translation_key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.updated,
    ),
)


class RequestsThisMonthSensor(HereRouteEntity, SensorEntity):
    """How many HERE requests this route has made this calendar month."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "requests"

    def __init__(self, coordinator: HereRouteCoordinator) -> None:
        super().__init__(coordinator, "requests_this_month")

    @property
    def native_value(self) -> int:
        return self.coordinator.requests_this_month


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HereRouteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(HereRouteSensor(coordinator, desc) for desc in SENSORS),
            RequestsThisMonthSensor(coordinator),
        ]
    )


class HereRouteSensor(HereRouteEntity, SensorEntity):
    """A sensor reading one value from the route data."""

    entity_description: HereSensorDescription

    def __init__(
        self, coordinator: HereRouteCoordinator, description: HereSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        return self.entity_description.value_fn(self.coordinator.data)
