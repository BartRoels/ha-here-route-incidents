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
from .const import CONF_DELAY_THRESHOLD, DEFAULT_DELAY_THRESHOLD_MIN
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
        [IncidentOnRouteSensor(coordinator), DisruptionSensor(coordinator)]
    )


class IncidentOnRouteSensor(HereRouteEntity, BinarySensorEntity):
    """On when HERE reports at least one incident on the route."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    # The incident list can be long and changes often: keep it out of the recorder.
    _unrecorded_attributes = frozenset({"incidents"})

    def __init__(self, coordinator: HereRouteCoordinator) -> None:
        super().__init__(coordinator, "incident_on_route")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.route.incidents)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        route = self.coordinator.data.route
        return {
            "incident_count": len(route.incidents),
            "incidents": [incident.as_dict() for incident in route.incidents],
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
        route = self.coordinator.data.route
        return bool(route.incidents) and route.delay_min >= self._threshold

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        route = self.coordinator.data.route
        return {
            "delay_minutes": round(route.delay_min, 1),
            "threshold_minutes": self._threshold,
            "worst_severity": route.max_criticality,
        }
