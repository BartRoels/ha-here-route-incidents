# Changelog

All notable changes to this project will be documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [0.1.0] - 2026-11-29

### Added
- One config entry per route (origin, destination, HERE API key). The API key is prefilled from an existing HERE Travel Time entry.
- `binary_sensor.incident_on_route` with the list of incidents as an attribute (type, criticality, description, validity, coordinates, distance from start). Planned roadworks are excluded by default
- `binary_sensor.disruption` — on when there is an incident on the route and traffic costs at least the configured number of minutes
- `sensor.incidents_on_route`, `sensor.roadworks_on_route`, `sensor.traffic_delay`, `sensor.worst_incident_severity`, `sensor.last_update`
- Options: refresh interval, disruption threshold, active time window (06:00–20:00 by default), weekdays only (on by default), count roadworks as incidents
- Re-authentication flow when HERE rejects the API key
- English and Dutch translations
- `scripts/test_route.py` to check HERE's response for a route without Home Assistant
