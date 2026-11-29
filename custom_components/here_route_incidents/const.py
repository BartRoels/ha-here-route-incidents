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
CONF_ACTIVE_FROM = "active_from"
CONF_ACTIVE_UNTIL = "active_until"
CONF_WEEKDAYS_ONLY = "weekdays_only"
CONF_INCLUDE_ROADWORKS = "include_roadworks"

DEFAULT_INCLUDE_ROADWORKS = False
DEFAULT_SCAN_INTERVAL_MIN = 5
DEFAULT_DELAY_THRESHOLD_MIN = 8
DEFAULT_ACTIVE_FROM = "00:00:00"
DEFAULT_ACTIVE_UNTIL = "23:59:59"
DEFAULT_WEEKDAYS_ONLY = False

# Core integration whose API key we offer to reuse
HERE_TRAVEL_TIME_DOMAIN = "here_travel_time"

SEVERITY_OPTIONS = ["none", "low", "minor", "major", "critical"]
