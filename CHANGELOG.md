# Changelog

All notable changes to this project will be documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [0.7.0] - 2026-11-29

### Added
- Incidents now have `location` (for example "E40, Aalst"), `road` (from the route response, no extra request) and `place` (town from HERE Reverse Geocoding, one lookup per incident, cached). Option and switch *Place names for incidents* (on by default). Only incident coordinates are sent

## [0.6.1] - 2026-11-29

### Changed
- *Alternative routes* now defaults to 1, so *Best route* works out of the box (set 0 to turn off)

## [0.6.0] - 2026-11-29

### Added
- Best route and alternatives (off by default): option *Alternative routes* (0-2), `sensor.best_route` with the roads of the fastest route and the alternatives with extra minutes, option *Preferred route* and `binary_sensor.reroute_advised`
- Number entity *Alternative routes* and text entity *Preferred route*
- README: dashboard card example for the best route
- `scripts/test_alternatives.py`: check what alternative routes HERE returns for your trip, with labels, travel times, incidents and how much each alternative follows the same roads as the best route

## [0.5.0] - 2026-11-29

### Added
- *Google Maps route* sensor: the directions link as the entity state (compact, at most 255 characters, so it drops waypoints until it fits). Disabled by default because the link contains the route's start and end coordinates and states are stored in the history

## [0.4.0] - 2026-11-29

### Added
- Google Maps link per incident (`maps_url` in the `incidents` and `roadworks` attributes)
- `route_map_url` attribute on the *Incident on route* sensor: Google Maps directions for the route with the incidents as stops. It is not recorded, because it contains the route's start and end coordinates

## [0.3.1] - 2026-11-29

### Changed
- The morning and evening periods are now called *Block 1* and *Block 2* (names and documentation only). Existing settings keep working. Entity ids that were already created keep their old names (for example `..._morning_period_enabled`) and only the displayed name changes; rename them in the entity settings if you like

## [0.3.0] - 2026-11-29

### Added
- *Morning period enabled* and *Evening period enabled* switches (and options) to turn each period on or off without changing its times. A period that is off makes no requests

## [0.2.2] - 2026-11-29

### Fixed
- Pressing the Refresh button failed with "type object 'datetime.time' has no attribute 'monotonic'" (introduced in 0.2.0)

## [0.2.1] - 2026-11-29

### Security
- HTTP error messages from HERE no longer include the response body (it can echo your coordinates into logs), only HERE's error code and title
- Example coordinates in the docs and form hints are HERE's Berlin sample, not locations in Belgium
- README: privacy section covers home address, backups, logs and a tip to use a point near, not at, your front door

### Added
- Integration icon (`assets/icon.svg`, PNG copy in `custom_components/here_route_incidents/brand/icon.png`) shown in the README

## [0.2.0] - 2026-11-29

### Changed
- The single *Active from / until* window is replaced by a morning period (default 06:00–10:00) and an evening period (default 15:00–19:00). Requests are made on the refresh interval inside these periods only. The old window entities are removed automatically. Check the new periods after updating
- Default refresh interval is now 15 minutes (was 10). Defaults use about 700 requests per route per month

## [0.1.7] - 2026-11-29

### Added
- *HERE requests this month* diagnostic sensor per route (persistent counter, resets each calendar month)

## [0.1.6] - 2026-11-29

### Added
- All options are available as entities (switches, numbers, time) on each route's device
### Changed
- Changing an option no longer reloads the integration and costs no HERE request

## [0.1.5] - 2026-11-29

### Fixed
- 0.1.4 shipped with an empty manifest.json and must not be used. 0.1.5 contains the same changes with a valid manifest

## [0.1.4] - 2026-11-29

### Fixed
- Setup form showed no fields in some clients: the map pickers are replaced by latitude and longitude fields

## [0.1.3] - 2026-11-29

### Added
- Travel time (with traffic) and Distance sensors, so the core HERE Travel Time integration is no longer needed
- README: monthly request table for HERE's 5,000-request free plan

## [0.1.2] - 2026-11-29

### Added
- Refresh button per route: queries HERE once, also outside the active window
- Option *Refresh automatically*: turn off for a manual-only setup (no timer)

### Changed
- Default refresh interval is now 10 minutes (was 5), halving the default request usage

## [0.1.1] - 2026-11-29

### Changed
- Requests to HERE are only made between 06:00 and 20:00 by default (adjustable). Outside the window the last values are kept
- Weekdays only is now on by default. Saturday and Sunday make no requests

### Security
- The API key field is masked in the config and re-authentication forms
- The route's unique id is a hash, so home coordinates are not stored in it
- Invalid or unexpected responses from HERE give a clean error, and an error never contains the API key
- GitHub workflows run with read-only token permissions
- README: privacy and security section; raw HERE responses are git-ignored

## [0.1.0] - 2026-11-29

### Added
- One config entry per route (origin, destination, HERE API key). The API key is prefilled from an existing HERE Travel Time entry.
- `binary_sensor.incident_on_route` with the list of incidents as an attribute (type, criticality, description, validity, coordinates, distance from start). Planned roadworks are excluded by default
- `binary_sensor.disruption` — on when there is an incident on the route and traffic costs at least the configured number of minutes
- `sensor.incidents_on_route`, `sensor.roadworks_on_route`, `sensor.traffic_delay`, `sensor.worst_incident_severity`, `sensor.last_update`
- Options: refresh interval, disruption threshold, active time window, weekdays only, count roadworks as incidents
- Re-authentication flow when HERE rejects the API key
- English and Dutch translations
- `scripts/test_route.py` to check HERE's response for a route without Home Assistant
