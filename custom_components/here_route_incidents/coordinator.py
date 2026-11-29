"""DataUpdateCoordinator for HERE Route Incidents."""

from __future__ import annotations

import logging
import time
from typing import Any
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from datetime import time as dt_time

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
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
    CONF_ALTERNATIVES,
    CONF_AUTO_REFRESH,
    CONF_DESTINATION_LATITUDE,
    CONF_DESTINATION_LONGITUDE,
    CONF_EVENING_ENABLED,
    CONF_EVENING_FROM,
    CONF_EVENING_UNTIL,
    CONF_INCLUDE_ROADWORKS,
    CONF_PLACE_NAMES,
    CONF_MORNING_ENABLED,
    CONF_MORNING_FROM,
    CONF_MORNING_UNTIL,
    CONF_ORIGIN_LATITUDE,
    CONF_ORIGIN_LONGITUDE,
    CONF_SCAN_INTERVAL_MIN,
    CONF_WEEKDAYS_ONLY,
    DEFAULT_ALTERNATIVES,
    DEFAULT_AUTO_REFRESH,
    DEFAULT_EVENING_ENABLED,
    DEFAULT_EVENING_FROM,
    DEFAULT_EVENING_UNTIL,
    DEFAULT_INCLUDE_ROADWORKS,
    DEFAULT_PLACE_NAMES,
    MAX_PLACE_LOOKUPS_PER_UPDATE,
    PLACE_CACHE_SIZE,
    DEFAULT_MORNING_ENABLED,
    DEFAULT_MORNING_FROM,
    DEFAULT_MORNING_UNTIL,
    DEFAULT_SCAN_INTERVAL_MIN,
    DEFAULT_WEEKDAYS_ONLY,
    DOMAIN,
    MANUAL_REFRESH_COOLDOWN_S,
)

_LOGGER = logging.getLogger(__name__)


def _in_window(current: dt_time, start_raw: str, end_raw: str) -> bool:
    """True when current is inside start..end (inclusive). Handles past-midnight."""
    start = dt_util.parse_time(str(start_raw))
    end = dt_util.parse_time(str(end_raw))
    if start is None or end is None:
        return False
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end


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
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            config_entry=entry,
            update_interval=self._interval_from(entry),
        )
        self._force = False
        self._places: dict[str, str | None] = {}
        self._usage_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}.requests"
        )
        self._usage: dict[str, Any] = {"month": "", "count": 0}
        self._last_manual: float | None = None
        self._client = client
        self._origin = (
            entry.data[CONF_ORIGIN_LATITUDE],
            entry.data[CONF_ORIGIN_LONGITUDE],
        )
        self._destination = (
            entry.data[CONF_DESTINATION_LATITUDE],
            entry.data[CONF_DESTINATION_LONGITUDE],
        )

    @property
    def origin(self) -> tuple[float, float]:
        return self._origin

    @property
    def destination(self) -> tuple[float, float]:
        return self._destination

    @staticmethod
    def _this_month() -> str:
        return dt_util.now().strftime("%Y-%m")

    async def async_load_usage(self) -> None:
        """Load the saved request counter (survives restarts)."""
        stored = await self._usage_store.async_load()
        if isinstance(stored, dict) and isinstance(stored.get("count"), int):
            self._usage = {"month": str(stored.get("month", "")), "count": stored["count"]}

    @property
    def requests_this_month(self) -> int:
        """HERE requests made by this route in the current calendar month."""
        if self._usage["month"] != self._this_month():
            return 0
        return int(self._usage["count"])

    def _count_request(self) -> None:
        month = self._this_month()
        if self._usage["month"] != month:
            self._usage = {"month": month, "count": 0}
        self._usage["count"] += 1
        self._usage_store.async_delay_save(lambda: dict(self._usage), 30)

    async def async_remove_usage(self) -> None:
        await self._usage_store.async_remove()

    @staticmethod
    def _interval_from(entry: ConfigEntry) -> timedelta | None:
        """Refresh interval from the options; None = no timer (manual only)."""
        if not entry.options.get(CONF_AUTO_REFRESH, DEFAULT_AUTO_REFRESH):
            return None
        minutes = int(entry.options.get(CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN))
        return timedelta(minutes=max(1, minutes))

    @callback
    def apply_options(self) -> None:
        """Apply changed options without a reload and without an API request."""
        self.update_interval = self._interval_from(self.config_entry)
        if self.data is not None:
            include = bool(
                self.config_entry.options.get(
                    CONF_INCLUDE_ROADWORKS, DEFAULT_INCLUDE_ROADWORKS
                )
            )
            # Re-publishes the stored data (entities re-evaluate) and
            # reschedules the timer with the new interval.
            self.async_set_updated_data(replace(self.data, include_roadworks=include))

    def _in_active_window(self) -> bool:
        """True when HERE should be queried right now (local time).

        Active during the enabled morning and/or evening period.
        """
        options = self.config_entry.options
        now = dt_util.now()
        if options.get(CONF_WEEKDAYS_ONLY, DEFAULT_WEEKDAYS_ONLY) and now.weekday() >= 5:
            return False
        current = now.time()
        morning = options.get(CONF_MORNING_ENABLED, DEFAULT_MORNING_ENABLED) and _in_window(
            current,
            options.get(CONF_MORNING_FROM, DEFAULT_MORNING_FROM),
            options.get(CONF_MORNING_UNTIL, DEFAULT_MORNING_UNTIL),
        )
        evening = options.get(CONF_EVENING_ENABLED, DEFAULT_EVENING_ENABLED) and _in_window(
            current,
            options.get(CONF_EVENING_FROM, DEFAULT_EVENING_FROM),
            options.get(CONF_EVENING_UNTIL, DEFAULT_EVENING_UNTIL),
        )
        return bool(morning or evening)

    async def async_manual_refresh(self) -> bool:
        """Query HERE now, ignoring the active window.

        Returns False (and makes no request) when the previous manual refresh
        was less than MANUAL_REFRESH_COOLDOWN_S seconds ago.
        """
        now = time.monotonic()
        if (
            self._last_manual is not None
            and now - self._last_manual < MANUAL_REFRESH_COOLDOWN_S
        ):
            _LOGGER.debug("Manual refresh ignored: cooldown active")
            return False
        self._last_manual = now
        self._force = True
        try:
            await self.async_refresh()
        finally:
            self._force = False
        return True

    async def _async_add_place_names(self, route) -> None:
        """Add the town to incidents. One lookup per incident, then cached."""
        if not self.config_entry.options.get(CONF_PLACE_NAMES, DEFAULT_PLACE_NAMES):
            return
        include_roadworks = bool(
            self.config_entry.options.get(
                CONF_INCLUDE_ROADWORKS, DEFAULT_INCLUDE_ROADWORKS
            )
        )
        lookups = 0
        for incident in route.incidents:
            if incident.latitude is None or incident.longitude is None:
                continue
            if incident.is_roadwork and not include_roadworks:
                continue
            if incident.id not in self._places:
                if lookups >= MAX_PLACE_LOOKUPS_PER_UPDATE:
                    continue
                lookups += 1
                self._places[incident.id] = await self._client.async_get_place(
                    incident.latitude, incident.longitude, self.hass.config.language
                )
                while len(self._places) > PLACE_CACHE_SIZE:
                    self._places.pop(next(iter(self._places)))
            incident.place = self._places.get(incident.id)

    async def _async_update_data(self) -> HereRouteData:
        # Outside the window keep the last values and spend no API calls.
        # The very first refresh and manual refreshes always query.
        if self.data is not None and not self._force and not self._in_active_window():
            return self.data
        self._count_request()
        try:
            route = await self._client.async_get_route(
                self._origin,
                self._destination,
                int(self.config_entry.options.get(CONF_ALTERNATIVES, DEFAULT_ALTERNATIVES)),
            )
        except HereAuthError as err:
            raise ConfigEntryAuthFailed("HERE API key rejected") from err
        except HereApiError as err:
            raise UpdateFailed(str(err)) from err
        await self._async_add_place_names(route)
        return HereRouteData(
            route=route,
            updated=dt_util.utcnow(),
            include_roadworks=bool(
                self.config_entry.options.get(
                    CONF_INCLUDE_ROADWORKS, DEFAULT_INCLUDE_ROADWORKS
                )
            ),
        )
