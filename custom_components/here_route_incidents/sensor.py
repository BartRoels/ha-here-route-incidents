"""Sensors for HERE Route Incidents."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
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
from .api import google_maps_route_url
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


class BestRouteSensor(HereRouteEntity, SensorEntity):
    """The roads of HERE's best route right now, with the alternatives.

    Needs the option *Alternative routes* to be above 0: HERE only labels routes
    when it compares them with alternatives.
    """

    def __init__(self, coordinator: HereRouteCoordinator) -> None:
        super().__init__(coordinator, "best_route")

    @property
    def native_value(self) -> str | None:
        return self.coordinator.data.route.label

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        best = data.route
        alternatives = []
        for alt in best.alternatives:
            reported = [
                i for i in alt.incidents if data.include_roadworks or not i.is_roadwork
            ]
            alternatives.append(
                {
                    "route": alt.label,
                    "travel_time_min": alt.duration_min,
                    "extra_min": round(alt.duration_min - best.duration_min, 1),
                    "delay_min": alt.delay_min,
                    "length_km": alt.length_km,
                    "incidents": len(reported),
                }
            )
        return {
            "travel_time_min": best.duration_min,
            "alternative_count": len(alternatives),
            "alternatives": alternatives,
        }


class RouteMapSensor(HereRouteEntity, SensorEntity):
    """The Google Maps directions link for the route as the sensor state.

    Home Assistant states hold at most 255 characters, so the link is compact
    and drops waypoints until it fits. Disabled by default: the link contains
    the route's start and end coordinates, and states are stored in the history.
    """

    _attr_entity_registry_enabled_default = False
    _unrecorded_attributes = frozenset({"waypoints"})

    def __init__(self, coordinator: HereRouteCoordinator) -> None:
        super().__init__(coordinator, "route_map")

    @property
    def native_value(self) -> str:
        data = self.coordinator.data
        return google_maps_route_url(
            self.coordinator.origin,
            self.coordinator.destination,
            data.route.route_points,
            data.incidents,
            max_length=255,
        )

    @property
    def extra_state_attributes(self) -> dict[str, int]:
        url = self.native_value
        return {"waypoints": url.count("|") + 1 if "waypoints=" in url else 0}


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
            BestRouteSensor(coordinator),
            RouteMapSensor(coordinator),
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
