"""DataUpdateCoordinator for HERE Route Incidents."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    HereApiError,
    HereAuthError,
    HereRouteClient,
    Incident,
    RouteResult,
    worst_criticality,
)
from .const import (
    CONF_ACTIVE_FROM,
    CONF_ACTIVE_UNTIL,
    CONF_DESTINATION_LATITUDE,
    CONF_DESTINATION_LONGITUDE,
    CONF_INCLUDE_ROADWORKS,
    CONF_ORIGIN_LATITUDE,
    CONF_ORIGIN_LONGITUDE,
    CONF_SCAN_INTERVAL_MIN,
    CONF_WEEKDAYS_ONLY,
    DEFAULT_ACTIVE_FROM,
    DEFAULT_ACTIVE_UNTIL,
    DEFAULT_INCLUDE_ROADWORKS,
    DEFAULT_SCAN_INTERVAL_MIN,
    DEFAULT_WEEKDAYS_ONLY,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class HereRouteData:
    """What the entities read."""

    route: RouteResult
    updated: datetime  # when HERE was last queried
    include_roadworks: bool = DEFAULT_INCLUDE_ROADWORKS

    @property
    def incidents(self) -> list[Incident]:
        """Incidents that count: roadworks only when the option is on."""
        return self.route.select(self.include_roadworks)

    @property
    def roadworks(self) -> list[Incident]:
        return self.route.roadworks

    @property
    def severity(self) -> str:
        return worst_criticality(self.incidents)


class HereRouteCoordinator(DataUpdateCoordinator[HereRouteData]):
    """Polls HERE for one route, only inside the configured active window."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: HereRouteClient
    ) -> None:
        interval = int(entry.options.get(CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN))
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            config_entry=entry,
            update_interval=timedelta(minutes=max(1, interval)),
        )
        self._client = client
        self._origin = (
            entry.data[CONF_ORIGIN_LATITUDE],
            entry.data[CONF_ORIGIN_LONGITUDE],
        )
        self._destination = (
            entry.data[CONF_DESTINATION_LATITUDE],
            entry.data[CONF_DESTINATION_LONGITUDE],
        )

    def _in_active_window(self) -> bool:
        """True when HERE should be queried right now (local time)."""
        options = self.config_entry.options
        now = dt_util.now()
        if options.get(CONF_WEEKDAYS_ONLY, DEFAULT_WEEKDAYS_ONLY) and now.weekday() >= 5:
            return False
        start = dt_util.parse_time(options.get(CONF_ACTIVE_FROM, DEFAULT_ACTIVE_FROM))
        end = dt_util.parse_time(options.get(CONF_ACTIVE_UNTIL, DEFAULT_ACTIVE_UNTIL))
        if start is None or end is None:
            return True
        current = now.time()
        if start <= end:
            return start <= current <= end
        return current >= start or current <= end  # window spans midnight

    async def _async_update_data(self) -> HereRouteData:
        # Outside the window keep the last values and spend no API calls.
        # The very first refresh always queries so entities start with a value.
        if self.data is not None and not self._in_active_window():
            return self.data
        try:
            route = await self._client.async_get_route(self._origin, self._destination)
        except HereAuthError as err:
            raise ConfigEntryAuthFailed("HERE API key rejected") from err
        except HereApiError as err:
            raise UpdateFailed(str(err)) from err
        return HereRouteData(
            route=route,
            updated=dt_util.utcnow(),
            include_roadworks=bool(
                self.config_entry.options.get(
                    CONF_INCLUDE_ROADWORKS, DEFAULT_INCLUDE_ROADWORKS
                )
            ),
        )
