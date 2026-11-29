"""Binary sensors for HERE Route Incidents."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HereRouteConfigEntry
from .api import google_maps_route_url, route_matches
from .const import (
    CONF_DELAY_THRESHOLD,
    CONF_PREFERRED_ROUTE,
    DEFAULT_DELAY_THRESHOLD_MIN,
    DEFAULT_PREFERRED_ROUTE,
)
from .coordinator import HereRouteCoordinator
from .entity import HereRouteEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HereRouteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            IncidentOnRouteSensor(coordinator),
            DisruptionSensor(coordinator),
            RerouteAdvisedSensor(coordinator),
        ]
    )


class IncidentOnRouteSensor(HereRouteEntity, BinarySensorEntity):
    """On when HERE reports at least one incident on the route."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    # The incident lists can be long and change often: keep them out of the recorder.
    _unrecorded_attributes = frozenset({"incidents", "roadworks", "route_map_url"})

    def __init__(self, coordinator: HereRouteCoordinator) -> None:
        super().__init__(coordinator, "incident_on_route")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.incidents)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        return {
            "incident_count": len(data.incidents),
            "incidents": [incident.as_dict() for incident in data.incidents],
            "roadworks_count": len(data.roadworks),
            "roadworks": [incident.as_dict() for incident in data.roadworks],
            # Google Maps directions with the incidents as stops. Contains the
            # route's start and end coordinates, so it is not recorded.
            "route_map_url": google_maps_route_url(
                self.coordinator.origin,
                self.coordinator.destination,
                data.route.route_points,
                data.incidents,
            ),
        }


class DisruptionSensor(HereRouteEntity, BinarySensorEntity):
    """On when there is an incident on the route AND traffic costs real time."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: HereRouteCoordinator) -> None:
        super().__init__(coordinator, "disruption")

    @property
    def _threshold(self) -> float:
        return float(
            self.coordinator.config_entry.options.get(
                CONF_DELAY_THRESHOLD, DEFAULT_DELAY_THRESHOLD_MIN
            )
        )

    @property
    def is_on(self) -> bool:
        data = self.coordinator.data
        return bool(data.incidents) and data.route.delay_min >= self._threshold

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        return {
            "delay_minutes": data.route.delay_min,
            "threshold_minutes": self._threshold,
            "worst_severity": data.severity,
        }


class RerouteAdvisedSensor(HereRouteEntity, BinarySensorEntity):
    """On when HERE's best route is not (or no longer) your usual route.

    Needs *Alternative routes* above 0 and a *Preferred route* (the roads of
    your usual route, for example "E40"). Unknown until both are set.
    """

    def __init__(self, coordinator: HereRouteCoordinator) -> None:
        super().__init__(coordinator, "reroute_advised")

    @property
    def _preferred(self) -> str:
        return str(
            self.coordinator.config_entry.options.get(
                CONF_PREFERRED_ROUTE, DEFAULT_PREFERRED_ROUTE
            )
            or ""
        )

    @property
    def is_on(self) -> bool | None:
        matches = route_matches(self.coordinator.data.route.label, self._preferred)
        return None if matches is None else not matches

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        route = self.coordinator.data.route
        return {
            "best_route": route.label,
            "preferred_route": self._preferred or None,
            "best_route_travel_time_min": route.duration_min,
        }
