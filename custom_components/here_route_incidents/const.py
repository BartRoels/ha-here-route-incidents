"""Constants for HERE Route Incidents."""

from __future__ import annotations

DOMAIN = "here_route_incidents"

# Config entry data
CONF_ORIGIN = "origin"
CONF_DESTINATION = "destination"
CONF_ORIGIN_LATITUDE = "origin_latitude"
CONF_ORIGIN_LONGITUDE = "origin_longitude"
CONF_DESTINATION_LATITUDE = "destination_latitude"
CONF_DESTINATION_LONGITUDE = "destination_longitude"

# Options
CONF_SCAN_INTERVAL_MIN = "scan_interval"
CONF_DELAY_THRESHOLD = "delay_threshold"
CONF_MORNING_ENABLED = "morning_enabled"
CONF_EVENING_ENABLED = "evening_enabled"
CONF_MORNING_FROM = "morning_from"
CONF_MORNING_UNTIL = "morning_until"
CONF_EVENING_FROM = "evening_from"
CONF_EVENING_UNTIL = "evening_until"
CONF_WEEKDAYS_ONLY = "weekdays_only"
CONF_INCLUDE_ROADWORKS = "include_roadworks"
CONF_AUTO_REFRESH = "auto_refresh"
CONF_ALTERNATIVES = "alternative_routes"
CONF_PREFERRED_ROUTE = "preferred_route"

DEFAULT_INCLUDE_ROADWORKS = False
DEFAULT_SCAN_INTERVAL_MIN = 15
DEFAULT_AUTO_REFRESH = True
DEFAULT_ALTERNATIVES = 1
CONF_PLACE_NAMES = "place_names"
DEFAULT_PLACE_NAMES = True
MAX_PLACE_LOOKUPS_PER_UPDATE = 5
PLACE_CACHE_SIZE = 200
DEFAULT_PREFERRED_ROUTE = ""
# Minimum seconds between two manual refreshes (protects the request budget)
MANUAL_REFRESH_COOLDOWN_S = 30
DEFAULT_DELAY_THRESHOLD_MIN = 8
DEFAULT_MORNING_ENABLED = True
DEFAULT_EVENING_ENABLED = True
DEFAULT_MORNING_FROM = "06:00:00"
DEFAULT_MORNING_UNTIL = "10:00:00"
DEFAULT_EVENING_FROM = "15:00:00"
DEFAULT_EVENING_UNTIL = "19:00:00"
DEFAULT_WEEKDAYS_ONLY = True

# Core integration whose API key we offer to reuse
HERE_TRAVEL_TIME_DOMAIN = "here_travel_time"

SEVERITY_OPTIONS = ["none", "low", "minor", "major", "critical"]
