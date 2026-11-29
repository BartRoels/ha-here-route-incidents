<p align="center">
  <img src="https://raw.githubusercontent.com/BartRoels/ha-here-route-incidents/main/assets/icon.png" alt="HERE Route Incidents icon" width="128">
</p>

# HERE Route Incidents — Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)

Shows the **traffic incidents on your own route** and how much time traffic costs you, using the HERE Routing API v8.

The built-in *HERE Travel Time* integration only gives you travel times. This integration asks HERE for the same route and also returns the incidents that sit **on that route** (accidents, roadworks, closures), so you do not need to draw a corridor or filter by road name yourself.

## Entities (per route)

| Entity | Type | Description |
|---|---|---|
| `binary_sensor.<name>_incident_on_route` | Binary sensor | On when HERE reports at least one incident on the route (planned roadworks excluded by default). The `incidents` and `roadworks` attributes list each one: type, criticality, description, validity, coordinates, distance from the start and a Google Maps link. The `route_map_url` attribute is a Google Maps directions link for the route with the incidents as stops |
| `binary_sensor.<name>_disruption` | Binary sensor | On when there is an incident **and** traffic costs at least the configured number of minutes |
| `sensor.<name>_incidents_on_route` | Sensor | Number of incidents on the route (planned roadworks excluded by default) |
| `sensor.<name>_roadworks_on_route` | Sensor | Number of planned roadworks on the route |
| `sensor.<name>_travel_time` | Sensor | Travel time in minutes with live traffic |
| `sensor.<name>_distance` | Sensor | Route length in km |
| `sensor.<name>_traffic_delay` | Sensor | Minutes lost to traffic (duration with traffic minus duration without) |
| `sensor.<name>_worst_incident_severity` | Sensor | none / low / minor / major / critical |
| `sensor.<name>_last_update` | Sensor (diagnostic) | When HERE was last queried |
| `sensor.<name>_here_requests_this_month` | Sensor (diagnostic) | HERE requests this route has made in the current calendar month. Survives restarts, resets on the 1st |
| `sensor.<name>_google_maps_route` | Sensor (disabled by default) | The Google Maps directions link as the sensor state, see [Google Maps links](#where-are-the-incidents-google-maps-links) |
| `sensor.<name>_best_route` | Sensor | Roads of HERE's best route right now, for example `via E40, E19`. Needs *Alternative routes* above 0. Attributes list the alternatives with extra minutes, length and incidents |
| `binary_sensor.<name>_reroute_advised` | Binary sensor | On when the best route does not contain the roads of your *Preferred route*. Unknown until both options are set |
| `button.<name>_refresh` | Button | Queries HERE once, right now (see [Keeping the cost low](#keeping-the-cost-low)) |

### Settings as entities

All options (see [Options](#options)) are also available as entities on each route's device (category *Configuration*): *Refresh automatically*, *Block 1 enabled*, *Block 2 enabled*, *Weekdays only* and *Count roadworks as incidents* and *Place names for incidents* (switches), *Refresh interval*, *Disruption threshold* and *Alternative routes* (numbers), *Preferred route* (text), *Block 1 from/until* and *Block 2 from/until* (time). Changes apply immediately, without a reload and without a HERE request, so you can put them on a dashboard or change them from an automation. The **Configure** dialog edits the same values.

## Installation

### HACS (recommended)
1. Add `https://github.com/BartRoels/ha-here-route-incidents` as a **custom repository** in HACS (type: Integration)
2. Install **HERE Route Incidents**
3. Restart Home Assistant

### Manual
Copy the `custom_components/here_route_incidents` folder to your `/config/custom_components/` directory and restart.

## Get a HERE API key

You need a HERE account and an API key. Follow HERE's official guides:

- [Get started with the HERE Routing API](https://docs.here.com/routing/docs/routing-get-started) (account, app and API key in a few steps)
- [How to authorize with an API key](https://docs.here.com/identity-and-access-management/docs/plat-using-apikeys) (sign in to the HERE platform, open **Access Manager**, register an app, then **Credentials → API Keys → Create API key**)

Use an **API key**, not OAuth credentials. A free HERE account is enough for this integration. Create a separate app and key for Home Assistant, so you can follow its usage and revoke it on its own. If you already use the built-in *HERE Travel Time* integration, its key is prefilled in the setup form.

## Configuration

Go to **Settings → Devices & Services → Add Integration** and search for **HERE Route Incidents**.

| Field | Description |
|---|---|
| **Name** | For example "Commute Home to Work" |
| **HERE API key** | See [Get a HERE API key](#get-a-here-api-key). Masked in the form |
| **Origin latitude / longitude** | Decimal degrees, for example `52.5308` and `13.3847`. Prefilled with your Home Assistant home location |
| **Destination latitude / longitude** | Decimal degrees. In Google Maps, right-click a place and click the coordinates at the top of the menu to copy them |

The setup form makes one real request to HERE to check the key and the route. Add one entry per route. For a round trip, add the reverse direction as a second entry. Each route has its own options.

### Options

Open **Settings → Devices & Services → HERE Route Incidents**, then **⋮ → Configure** on the route, or use the settings entities on the route's device page. Changes apply immediately, without a reload and without a HERE request.

| Option | Default | Description |
|---|---|---|
| Refresh automatically | on | Off = no timer. HERE is only queried at start-up and when you press the **Refresh** button (cheapest) |
| Refresh interval | 15 min | Minutes between HERE requests (automatic refresh only) |
| Disruption threshold | 8 min | Delay at which the disruption sensor turns on (when there is also an incident) |
| Block 1 enabled | on | Off = no requests in block 1, without changing its times |
| Block 1 from / until | 06:00–10:00 | Requests are made on the refresh interval during this block (by default the morning commute). If *until* is earlier than *from*, the block runs past midnight |
| Block 2 enabled | on | Off = no requests in block 2 |
| Block 2 from / until | 15:00–19:00 | Same for block 2 (by default the afternoon commute). Outside block 1 and block 2 no requests are made and the last values are kept |
| Weekdays only | on | No requests on Saturday and Sunday (the last values are kept). Turn off to poll every day |
| Alternative routes | 1 | Also asks HERE for this many other routes (0 = off, max 2), so the best route can be named and compared. May count as extra HERE transactions, check your HERE usage dashboard |
| Preferred route | empty | Roads of your usual route, for example `E40`. *Reroute advised* turns on when the best route does not contain them |
| Place names for incidents | on | Adds the road (from the route response, free) and the town (HERE Reverse Geocoding, one request per incident, remembered) to every incident as `location`, `road` and `place`. Only the incident coordinates are sent, never your start or end |
| Count roadworks as incidents | off | Planned roadworks (some last for months) are only counted in the roadworks sensor. Turn this on to include them in the incident and disruption sensors |

## Keeping the cost low

Every refresh is **one HERE request per route**. HERE's free Base Plan currently includes **5,000 requests per month** (it used to be 30,000; check your plan on the HERE platform, as plans change). Requests are only made inside block 1 and block 2, on weekdays, every refresh interval. Roughly what that uses with the defaults (every 15 minutes, block 1 06:00–10:00 and block 2 15:00–19:00):

| Routes | Defaults (15 min) | Every 10 min |
|---|---|---|
| 1 | ~700 / month | ~1,100 / month |
| 2 | ~1,400 / month | ~2,200 / month |
| 3 | ~2,150 / month | ~3,250 / month |
| 4 | ~2,850 / month | ~4,350 / month |

To stay well inside the free plan:

1. **Do not run the built-in *HERE Travel Time* integration next to this one.** It polls around the clock on the same key and quota, and Home Assistant raises the repair "More than one HERE Travel Time integration detected" when you have several. This integration has *Travel time* and *Distance* sensors too: switch your dashboards and automations over, then remove the built-in entries.
2. **Narrow the blocks to your real commute.** Block 1 and block 2 are options per route. If a route is only driven in the morning, switch block 2 off, or shorten both (for example 07:00–09:00 and 16:00–18:00).
3. **Use a longer interval.** 15 minutes is the default. 20 or 30 minutes is enough for a commute you plan ahead.
4. **Keep *Weekdays only* on** if you do not commute at the weekend. Weekend days cost nothing.
5. **Switch a block off when you do not need it.** Turn *Block 1 enabled* or *Block 2 enabled* off (for example on holiday or when working from home), manually or from an automation. A block that is off makes no requests.
6. **Go manual.** Turn *Refresh automatically* off and press the route's **Refresh** button only when it matters, for example from an automation when you leave the house or at the time you normally depart. The button also works outside block 1 and block 2. Presses within 30 seconds of each other are ignored.

   ```yaml
   action: button.press
   target:
     entity_id: button.work_refresh   # your route's Refresh button
   ```

7. **Only add the routes you need.** Every route is its own request on every refresh.
8. **Disable a route you do not use for a while** (**Disable** on its entry): a disabled entry makes no requests.
9. **Mind the side effects.** Starting or restarting Home Assistant, adding a route and reloading the integration each make one request per route.
10. **Watch your usage.** Each route has a *HERE requests this month* sensor. Add them together for the total of this integration (it does not include other apps on the same key, so HERE's usage dashboard stays the source of truth).
11. **Use a separate key and a usage alert.** A separate API key per purpose lets you see what uses the quota. In your HERE account, open **Billing & Usage** for the usage report and set a usage alert (for example at 80% of the free quota), so a wrong interval can never run up costs.

## Check your route first

Incident data depends on HERE's coverage of your region. Before installing, you can see what HERE returns for your route (one request):

```bash
pip install aiohttp
export HERE_API_KEY="your key"   # see "Get a HERE API key"
python3 scripts/test_route.py --origin 52.5308,13.3847 --destination 52.5264,13.3686
```

Use your own coordinates. The script prints the travel time with and without traffic and every incident on the route. No coordinates or keys are stored in this repository.

To see whether HERE offers useful alternative routes for your trip (different roads, not the same road a few metres apart), use the second script. It makes one request and compares the best route with up to two alternatives:

```bash
python3 scripts/test_alternatives.py --origin 52.5308,13.3847 --destination 52.5264,13.3686 --alternatives 2
```

## Where are the incidents? Google Maps links

HERE gives a position for each incident, not a street name. The integration turns these into Google Maps links, without any extra request to HERE or Google:

- **Per incident:** every entry in the `incidents` and `roadworks` attributes has a `maps_url` that opens that spot in Google Maps.
- **Whole route:** the `route_map_url` attribute of the *Incident on route* sensor opens Google Maps directions from your start to your destination, with the incidents as stops (most severe first, up to five). Google Maps allows nine waypoints in a link, so the remaining ones are spread along HERE's route to make Google follow the same road.

- **As an entity state:** the sensor `sensor.<name>_google_maps_route` has the link as its state, so you can show it on a dashboard or read it with `states(...)`. It is **disabled by default**: the link contains your route's start and end coordinates and a state is stored in the Home Assistant history. Enable it under **Settings → Devices & services → HERE Route Incidents → entities** (or the entity's settings), and consider excluding it from the recorder. Home Assistant states hold at most 255 characters, so this version of the link is compact and drops waypoints until it fits (route points first, then the least severe incidents). The `route_map_url` attribute keeps all nine waypoints.

Good to know: Google shows the incidents as numbered stops and snaps each one to the nearest road, so on a motorway a stop can land on a parallel road or ramp and the suggested route can differ slightly from HERE's. The link is a way to see where things are, not a replacement for navigation. `route_map_url` contains your route's start and end coordinates, so the attribute is not stored in the Home Assistant history. Think about that before you send it to others (see [Privacy and security](#privacy-and-security)).

## Best route and alternatives

With *Alternative routes* at 1 (default) or 2, HERE also returns other routes. `sensor.<name>_best_route` then shows the roads of the fastest one, and its `alternatives` attribute lists the others with their extra minutes. Fill in *Preferred route* (for example `E40`) to get `binary_sensor.<name>_reroute_advised`. Use `scripts/test_alternatives.py` first to see what HERE returns for your trip.

A card with the route name, the roads of the best route and the travel time on the right, built with the Mushroom template card:

```yaml
type: custom:mushroom-template-card
primary: Home to work
secondary: "{{ states('sensor.home_to_work_best_route') }}"
icon: mdi:office-building
badge_icon: >-
  {{ 'mdi:alert' if is_state('binary_sensor.home_to_work_reroute_advised', 'on') else '' }}
entity: sensor.home_to_work_travel_time
layout: horizontal
tap_action:
  action: more-info
```

Without custom cards, a plain tile card works too:

```yaml
type: tile
entity: sensor.home_to_work_best_route
name: Home to work
vertical: false
```

Replace `home_to_work` with your route name. Alternatives may use extra HERE transactions (unconfirmed). Set the option to 0 to turn them off.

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
      data:
        # Tapping the notification opens the route with the incidents in Google Maps
        url: "{{ state_attr('binary_sensor.commute_home_to_work_incident_on_route', 'route_map_url') }}"
        clickAction: "{{ state_attr('binary_sensor.commute_home_to_work_incident_on_route', 'route_map_url') }}"
```

Entity IDs depend on the name you gave the route.

## How it works

One request per refresh (per route) to `https://router.hereapi.com/v8/routes` with `return=polyline,incidents,summary` and `spans=incidents`:

- `summary.duration` (with traffic) minus `summary.baseDuration` gives the traffic delay.
- Each `span` says where along the route an incident sits. The route polyline is decoded to turn that position into coordinates and a distance from the start.

## Privacy and security

- **What is sent to HERE:** your API key and the origin and destination coordinates of each route, on every refresh, over HTTPS to `router.hereapi.com`. With *Place names for incidents* on, the coordinates of each incident (a point on the road, not your start or end) also go to `revgeocode.search.hereapi.com`, once per incident. Nothing else leaves your Home Assistant.
- **Your home address:** the integration never asks for or stores an address, only coordinates, and only in your own Home Assistant configuration. The setup form prefills the origin with your Home Assistant home location, locally. The repository, its history and the examples contain no personal coordinates (examples use HERE's own Berlin sample).
- **Do not use your exact front door.** Incident detection works the same from the nearest junction or the end of your street. Use a point a few hundred metres away and HERE never receives your exact home location.
- **What is stored:** the API key and coordinates are stored in your Home Assistant configuration, like any other integration. The API key field is masked in the UI. The route's unique id is a hash, so coordinates are not in it. Home Assistant backups contain them.
- **Entity attributes** show positions of incidents on the route. The exceptions are `route_map_url` and the *Google Maps route* sensor, which contain your start and end coordinates. The attribute is excluded from the recorder, and the sensor is disabled by default because its state would be stored in the history. Anyone who sees the link sees the coordinates.
- **Logs:** error messages never contain the API key, the request URL or your coordinates. When you share logs or open an issue, still check them first.
- **Use a separate HERE API key** for this integration and keep the request budget low (see [Keeping the cost low](#keeping-the-cost-low)).
- **Do not commit** raw responses saved with `--save`: they contain your route geometry. The repository ignores the usual file names.
- **Taking screenshots or sharing a dashboard?** The route name you chose is shown there. Pick a name that does not reveal an address.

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
