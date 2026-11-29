"""HERE Route Incidents — traffic incidents and delay on your own route.

Uses the HERE Routing API v8 to get the route, its travel time with and
without traffic, and the incidents that sit on that route.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import HereRouteClient
from .coordinator import HereRouteCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]

type HereRouteConfigEntry = ConfigEntry[HereRouteCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: HereRouteConfigEntry) -> bool:
    """Set up HERE Route Incidents from a config entry."""
    client = HereRouteClient(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    coordinator = HereRouteCoordinator(hass, entry, client)
    await coordinator.async_load_usage()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: HereRouteConfigEntry) -> None:
    """Apply changed options live (no reload, no HERE request)."""
    entry.runtime_data.apply_options()


async def async_unload_entry(hass: HomeAssistant, entry: HereRouteConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: HereRouteConfigEntry) -> None:
    """Delete the saved request counter when the route is removed."""
    from homeassistant.helpers.storage import Store

    from .const import DOMAIN

    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.requests").async_remove()
