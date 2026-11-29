"""Config flow for HERE Route Incidents."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_API_KEY, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from .api import HereApiError, HereAuthError, HereRouteClient
from .const import (
    CONF_ALTERNATIVES,
    CONF_AUTO_REFRESH,
    CONF_DELAY_THRESHOLD,
    CONF_DESTINATION_LATITUDE,
    CONF_DESTINATION_LONGITUDE,
    CONF_EVENING_ENABLED,
    CONF_EVENING_FROM,
    CONF_EVENING_UNTIL,
    CONF_INCLUDE_ROADWORKS,
    CONF_PLACE_NAMES,
    CONF_PREFERRED_ROUTE,
    CONF_MORNING_ENABLED,
    CONF_MORNING_FROM,
    CONF_MORNING_UNTIL,
    CONF_ORIGIN_LATITUDE,
    CONF_ORIGIN_LONGITUDE,
    CONF_SCAN_INTERVAL_MIN,
    CONF_WEEKDAYS_ONLY,
    DEFAULT_ALTERNATIVES,
    DEFAULT_AUTO_REFRESH,
    DEFAULT_DELAY_THRESHOLD_MIN,
    DEFAULT_EVENING_ENABLED,
    DEFAULT_EVENING_FROM,
    DEFAULT_EVENING_UNTIL,
    DEFAULT_INCLUDE_ROADWORKS,
    DEFAULT_PLACE_NAMES,
    DEFAULT_PREFERRED_ROUTE,
    DEFAULT_MORNING_ENABLED,
    DEFAULT_MORNING_FROM,
    DEFAULT_MORNING_UNTIL,
    DEFAULT_SCAN_INTERVAL_MIN,
    DEFAULT_WEEKDAYS_ONLY,
    DOMAIN,
    HERE_TRAVEL_TIME_DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


async def _check_route(
    hass, api_key: str, origin: tuple[float, float], destination: tuple[float, float]
) -> None:
    """Make one real request so a bad key or route fails in the form."""
    client = HereRouteClient(async_get_clientsession(hass), api_key)
    await client.async_get_route(origin, destination)


_LAT = NumberSelector(
    NumberSelectorConfig(min=-90, max=90, step="any", mode=NumberSelectorMode.BOX)
)
_LON = NumberSelector(
    NumberSelectorConfig(min=-180, max=180, step="any", mode=NumberSelectorMode.BOX)
)
_API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _route_unique_id(origin: tuple[float, float], destination: tuple[float, float]) -> str:
    """Stable id for a route. Hashed so home coordinates are not stored in it."""
    raw = (
        f"{origin[0]:.4f},{origin[1]:.4f}->{destination[0]:.4f},{destination[1]:.4f}"
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _error_for(err: Exception) -> str:
    if isinstance(err, HereAuthError):
        return "invalid_auth"
    if isinstance(err, HereApiError):
        return "cannot_connect"
    return "unknown"


class HereRouteIncidentsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for HERE Route Incidents."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HereRouteIncidentsOptionsFlow()

    def _existing_here_api_key(self) -> str:
        """API key of an already configured HERE Travel Time entry, if any."""
        for entry in self.hass.config_entries.async_entries(HERE_TRAVEL_TIME_DOMAIN):
            key = entry.data.get(CONF_API_KEY)
            if key:
                return key
        return ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            origin_pt = (
                float(user_input[CONF_ORIGIN_LATITUDE]),
                float(user_input[CONF_ORIGIN_LONGITUDE]),
            )
            destination_pt = (
                float(user_input[CONF_DESTINATION_LATITUDE]),
                float(user_input[CONF_DESTINATION_LONGITUDE]),
            )
            try:
                await _check_route(
                    self.hass, user_input[CONF_API_KEY], origin_pt, destination_pt
                )
            except Exception as err:  # noqa: BLE001
                if not isinstance(err, HereApiError):
                    _LOGGER.exception("Unexpected error validating HERE route")
                errors["base"] = _error_for(err)
            else:
                await self.async_set_unique_id(_route_unique_id(origin_pt, destination_pt))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={
                        CONF_API_KEY: user_input[CONF_API_KEY],
                        CONF_ORIGIN_LATITUDE: origin_pt[0],
                        CONF_ORIGIN_LONGITUDE: origin_pt[1],
                        CONF_DESTINATION_LATITUDE: destination_pt[0],
                        CONF_DESTINATION_LONGITUDE: destination_pt[1],
                    },
                )

        # Plain number fields: they render everywhere (the map picker did not
        # show up in some clients).
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): str,
                vol.Required(CONF_API_KEY): _API_KEY_SELECTOR,
                vol.Required(CONF_ORIGIN_LATITUDE): _LAT,
                vol.Required(CONF_ORIGIN_LONGITUDE): _LON,
                vol.Required(CONF_DESTINATION_LATITUDE): _LAT,
                vol.Required(CONF_DESTINATION_LONGITUDE): _LON,
            }
        )
        suggested = user_input or {
            CONF_API_KEY: self._existing_here_api_key(),
            CONF_ORIGIN_LATITUDE: round(self.hass.config.latitude, 5),
            CONF_ORIGIN_LONGITUDE: round(self.hass.config.longitude, 5),
        }
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            try:
                await _check_route(
                    self.hass,
                    user_input[CONF_API_KEY],
                    (entry.data[CONF_ORIGIN_LATITUDE], entry.data[CONF_ORIGIN_LONGITUDE]),
                    (
                        entry.data[CONF_DESTINATION_LATITUDE],
                        entry.data[CONF_DESTINATION_LONGITUDE],
                    ),
                )
            except Exception as err:  # noqa: BLE001
                if not isinstance(err, HereApiError):
                    _LOGGER.exception("Unexpected error during HERE re-auth")
                errors["base"] = _error_for(err)
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): _API_KEY_SELECTOR}),
            errors=errors,
        )


class HereRouteIncidentsOptionsFlow(OptionsFlow):
    """Options: polling interval, active window and disruption threshold."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_AUTO_REFRESH,
                    default=options.get(CONF_AUTO_REFRESH, DEFAULT_AUTO_REFRESH),
                ): BooleanSelector(),
                vol.Required(
                    CONF_SCAN_INTERVAL_MIN,
                    default=options.get(CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=60, step=1, mode=NumberSelectorMode.BOX,
                        unit_of_measurement="min",
                    )
                ),
                vol.Required(
                    CONF_DELAY_THRESHOLD,
                    default=options.get(CONF_DELAY_THRESHOLD, DEFAULT_DELAY_THRESHOLD_MIN),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=120, step=1, mode=NumberSelectorMode.BOX,
                        unit_of_measurement="min",
                    )
                ),
                vol.Required(
                    CONF_MORNING_ENABLED,
                    default=options.get(CONF_MORNING_ENABLED, DEFAULT_MORNING_ENABLED),
                ): BooleanSelector(),
                vol.Required(
                    CONF_MORNING_FROM,
                    default=options.get(CONF_MORNING_FROM, DEFAULT_MORNING_FROM),
                ): TimeSelector(),
                vol.Required(
                    CONF_MORNING_UNTIL,
                    default=options.get(CONF_MORNING_UNTIL, DEFAULT_MORNING_UNTIL),
                ): TimeSelector(),
                vol.Required(
                    CONF_EVENING_ENABLED,
                    default=options.get(CONF_EVENING_ENABLED, DEFAULT_EVENING_ENABLED),
                ): BooleanSelector(),
                vol.Required(
                    CONF_EVENING_FROM,
                    default=options.get(CONF_EVENING_FROM, DEFAULT_EVENING_FROM),
                ): TimeSelector(),
                vol.Required(
                    CONF_EVENING_UNTIL,
                    default=options.get(CONF_EVENING_UNTIL, DEFAULT_EVENING_UNTIL),
                ): TimeSelector(),
                vol.Required(
                    CONF_WEEKDAYS_ONLY,
                    default=options.get(CONF_WEEKDAYS_ONLY, DEFAULT_WEEKDAYS_ONLY),
                ): BooleanSelector(),
                vol.Required(
                    CONF_ALTERNATIVES,
                    default=options.get(CONF_ALTERNATIVES, DEFAULT_ALTERNATIVES),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=2, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(
                    CONF_PREFERRED_ROUTE,
                    description={
                        "suggested_value": options.get(
                            CONF_PREFERRED_ROUTE, DEFAULT_PREFERRED_ROUTE
                        )
                    },
                ): str,
                vol.Required(
                    CONF_PLACE_NAMES,
                    default=options.get(CONF_PLACE_NAMES, DEFAULT_PLACE_NAMES),
                ): bool,
                vol.Required(
                    CONF_INCLUDE_ROADWORKS,
                    default=options.get(
                        CONF_INCLUDE_ROADWORKS, DEFAULT_INCLUDE_ROADWORKS
                    ),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
