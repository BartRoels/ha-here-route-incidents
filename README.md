# HERE Route Incidents — Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)

Shows the **traffic incidents on your own route** and how much time traffic costs you, using the HERE Routing API v8.

The built-in *HERE Travel Time* integration only gives you travel times. This integration asks HERE for the same route and also returns the incidents that sit **on that route** (accidents, roadworks, closures), so you do not need to draw a corridor or filter by road name yourself.

## Entities (per route)

| Entity | Type | Description |
|---|---|---|
| `binary_sensor.<name>_incident_on_route` | Binary sensor | On when HERE reports at least one incident on the route (planned roadworks excluded by default). The `incidents` and `roadworks` attributes list each one: type, criticality, description, validity, coordinates and distance from the start |
| `binary_sensor.<name>_disruption` | Binary sensor | On when there is an incident **and** traffic costs at least the configured number of minutes |
| `sensor.<name>_incidents_on_route` | Sensor | Number of incidents on the route (planned roadworks excluded by default) |
| `sensor.<name>_roadworks_on_route` | Sensor | Number of planned roadworks on the route |
| `sensor.<name>_travel_time` | Sensor | Travel time in minutes with live traffic |
| `sensor.<name>_distance` | Sensor | Route length in km |
| `sensor.<name>_traffic_delay` | Sensor | Minutes lost to traffic (duration with traffic minus duration without) |
| `sensor.<name>_worst_incident_severity` | Sensor | none / low / minor / major / critical |
| `sensor.<name>_last_update` | Sensor (diagnostic) | When HERE was last queried |

### Settings as entities

All options are also available as entities on each route's device (category *Configuration*): *Refresh automatically*, *Weekdays only* and *Count roadworks as incidents* (switches), *Refresh interval* and *Disruption threshold* (numbers), *Active from* and *Active until* (time). Changes apply immediately, without a reload and without a HERE request, so you can put them on a dashboard or change them from an automation. The **Configure** dialog edits the same values.

## Installation

### HACS (recommended)
1. Add `https://github.com/BartRoels/ha-here-route-incidents` as a **custom repository** in HACS (type: Integration)
2. Install **HERE Route Incidents**
3. Restart Home Assistant

### Manual
Copy the `custom_components/here_route_incidents` folder to your `/config/custom_components/` directory and restart.

## Configuration

Go to **Settings → Devices & Services → Add Integration** and search for **HERE Route Incidents**.

| Field | Description |
|---|---|
| **Name** | For example "Commute Home to Work" |
| **HERE API key** | Prefilled when a HERE Travel Time entry already exists |
| **Origin / Destination** | Picked on the map |

Add one entry per route. For a round trip, add the reverse direction as a second entry.

### Options

Open the integration and choose **Configure**:

| Option | Default | Description |
|---|---|---|
| Refresh automatically | on | Off = no timer. HERE is only queried at start-up and when you press the **Refresh** button (cheapest) |
| Refresh interval | 10 min | Minutes between HERE requests (automatic refresh only) |
| Disruption threshold | 8 min | Delay at which the disruption sensor turns on (when there is also an incident) |
| Active from / until | 06:00–20:00 | Outside this window no requests are made and the last values are kept. If *until* is earlier than *from*, the window runs past midnight |
| Weekdays only | on | No requests on Saturday and Sunday (the last values are kept). Turn off to poll every day |
| Count roadworks as incidents | off | Planned roadworks (some last for months) are only counted in the roadworks sensor. Turn this on to include them in the incident and disruption sensors |

**Request budget:** every refresh is one HERE request per route. With the defaults (every 10 minutes, 06:00–20:00, weekdays only) that is 84 requests per route on a weekday, about 1,800 per month, and none at the weekend. Every 5 minutes doubles that. 

| Routes | Every 10 min (default) | Every 15 min |
|---|---|---|
| 1 | ~1,800 / month | ~1,200 / month |
| 2 | ~3,700 / month | ~2,400 / month |
| 3 | ~5,500 / month | ~3,600 / month |

HERE's current free Base Plan includes **5,000 requests per month** (it used to be 30,000), so two routes at the default fit, three need a longer interval, a narrower window or manual refresh. Set a usage alert at HERE.

**Replacing the core HERE Travel Time integration:** this integration also provides *Travel time* and *Distance* sensors, so you do not need the built-in *HERE Travel Time* integration for the same routes. It polls around the clock, uses the same API key and quota, and Home Assistant raises the repair "More than one HERE Travel Time integration detected" when you have several. Remove those entries after switching (update dashboards and automations that used their sensors first).

**Refresh button:** each route has a *Refresh* button that queries HERE once, also outside the active window or with automatic refresh off. Presses within 30 seconds of each other are ignored. Use it in an automation, for example when you leave the house, instead of polling all day:

```yaml
action: button.press
target:
  entity_id: button.work_refresh   # your route's Refresh button
```

## Check your route first

Incident data depends on HERE's coverage of your region. Before installing, you can see what HERE returns for your route:

```bash
pip install aiohttp
export HERE_API_KEY="your key"
python3 scripts/test_route.py --origin 51.05,3.72 --destination 50.85,4.35
```

Use your own coordinates. The script prints the travel time with and without traffic and every incident on the route. No coordinates or keys are stored in this repository.

## Example: notify when your commute is disrupted

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.commute_home_to_work_disruption
    to: "on"
actions:
  - action: notify.notify
    data:
      title: "Traffic on your commute"
      message: >
        {{ states('sensor.commute_home_to_work_incidents_on_route') }} incident(s),
        about {{ states('sensor.commute_home_to_work_traffic_delay') }} min delay.
```

Entity IDs depend on the name you gave the route.

## How it works

One request per refresh to `https://router.hereapi.com/v8/routes` with `return=polyline,incidents,summary` and `spans=incidents`:

- `summary.duration` (with traffic) minus `summary.baseDuration` gives the traffic delay.
- Each `span` says where along the route an incident sits. The route polyline is decoded to turn that position into coordinates and a distance from the start.

## Privacy and security

- **What is sent to HERE:** your API key and the origin and destination coordinates of each route, on every refresh, over HTTPS to `router.hereapi.com`. Nothing else leaves your Home Assistant.
- **What is stored:** the API key and coordinates are stored in your Home Assistant configuration, like any other integration. The API key field is masked in the UI. The route's unique id is a hash, so coordinates are not in it.
- **Incident coordinates** in the entity attributes are positions of incidents on the route, not your start or end point.
- **Use a separate HERE API key** for this integration if you can, and set a usage alert at HERE so a mistake in an automation or interval can never run up costs.
- **Do not commit** raw responses saved with `--save`: they contain your route geometry. The repository ignores the usual file names.

## Limitations

- Only incidents HERE knows about and links to your route show up. Coverage differs per country.
- HERE's incident description is short and has no queue length.
- The disruption sensor is a simple rule (incident **and** delay above the threshold), not a prediction.
- HERE labels planned works as type `construction`. Everything else (accidents, closures, hazards and so on) counts as an incident.

## Development

```bash
pip install aiohttp pytest
python3 -m pytest tests
```

The HERE client (`api.py`) has no Home Assistant imports, so it is tested on its own.
