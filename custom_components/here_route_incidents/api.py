"""HERE Routing v8 client that returns incidents along a route.

This module deliberately has no Home Assistant imports, so it can be tested
and run on its own (see scripts/test_route.py).

One request to the Routing API v8 with ``return=polyline,incidents,summary``
and ``spans=incidents`` returns the route, its duration with and without
traffic, and the traffic incidents that sit on the route itself.
"""

from __future__ import annotations

import asyncio
import re
import math
from dataclasses import dataclass, field
from typing import Any

import aiohttp

ROUTING_URL = "https://router.hereapi.com/v8/routes"
REVGEOCODE_URL = "https://revgeocode.search.hereapi.com/v1/revgeocode"
REQUEST_TIMEOUT = 20

# Order used to pick the "worst" incident. Unknown values count as "low".
CRITICALITY_ORDER = {"low": 1, "minor": 2, "major": 3, "critical": 4}


class HereApiError(Exception):
    """Any problem talking to the HERE API."""


class HereAuthError(HereApiError):
    """The API key was rejected."""


class HereRateLimitError(HereApiError):
    """HERE returned HTTP 429 (quota exceeded)."""


# --------------------------------------------------------------------------
# Flexible polyline decoding (https://github.com/heremaps/flexible-polyline)
# --------------------------------------------------------------------------

_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
_DECODE = {char: index for index, char in enumerate(_ALPHABET)}


def _decode_unsigned(encoded: str):
    """Yield the unsigned integers packed in a flexible polyline string."""
    result = 0
    shift = 0
    for char in encoded:
        try:
            value = _DECODE[char]
        except KeyError as err:
            raise ValueError(f"invalid polyline character {char!r}") from err
        result |= (value & 0x1F) << shift
        if value & 0x20:
            shift += 5
        else:
            yield result
            result = 0
            shift = 0
    if shift:
        raise ValueError("truncated polyline")


def _to_signed(value: int) -> int:
    return ~(value >> 1) if value & 1 else value >> 1


def decode_flexible_polyline(encoded: str) -> list[tuple[float, float]]:
    """Decode a HERE flexible polyline into (latitude, longitude) pairs.

    A third dimension (elevation etc.) is skipped if present.
    """
    values = iter(_decode_unsigned(encoded))
    try:
        version = next(values)
        header = next(values)
    except StopIteration as err:
        raise ValueError("empty polyline") from err
    if version != 1:
        raise ValueError(f"unsupported polyline version {version}")

    precision = header & 15
    third_dimension = (header >> 4) & 7
    dims = 3 if third_dimension else 2
    factor = 10**precision

    coords: list[tuple[float, float]] = []
    last = [0] * dims
    buffer: list[int] = []
    for raw in values:
        buffer.append(_to_signed(raw))
        if len(buffer) == dims:
            for i in range(dims):
                last[i] += buffer[i]
            coords.append((last[0] / factor, last[1] / factor))
            buffer = []
    return coords


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in metres between two (lat, lon) points."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    d_lat = lat2 - lat1
    d_lon = lon2 - lon1
    h = (
        math.sin(d_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(d_lon / 2) ** 2
    )
    return 2 * 6371000 * math.asin(math.sqrt(h))


# --------------------------------------------------------------------------
# Google Maps links
# --------------------------------------------------------------------------

GOOGLE_MAPS_MAX_WAYPOINTS = 9


def _coord(lat: float, lon: float) -> str:
    return f"{lat:.5f},{lon:.5f}"


def google_maps_place_url(latitude: float, longitude: float) -> str:
    """Link that opens one position in Google Maps."""
    return (
        "https://www.google.com/maps/search/?api=1&query="
        f"{_coord(latitude, longitude)}"
    )


def google_maps_route_url(
    origin: tuple[float, float],
    destination: tuple[float, float],
    route_points: list[tuple[float, float, float]],
    incidents: list["Incident"],
    max_waypoints: int = GOOGLE_MAPS_MAX_WAYPOINTS,
    max_length: int | None = None,
) -> str:
    """Google Maps directions link for the route, with the incidents as stops.

    The incidents (most severe first, up to five) are waypoints. The remaining
    waypoints are points spread along HERE's route, so Google follows that road
    and not its own preferred one. Google Maps allows at most nine waypoints.

    With max_length (for example 255, the limit of a Home Assistant state) the
    link is written compactly and waypoints are dropped until it fits: first the
    route points, then the least severe incidents.
    """
    located = [i for i in incidents if i.latitude is not None and i.longitude is not None]
    located.sort(
        key=lambda i: (
            -CRITICALITY_ORDER.get((i.criticality or "").lower(), 1),
            i.distance_km or 0.0,
        )
    )
    # (lat, lon, km from start, is_incident), incidents in severity order
    chosen = [
        (i.latitude, i.longitude, i.distance_km or 0.0, True)  # type: ignore[misc]
        for i in located[: min(5, max_waypoints)]
    ]
    stops = list(chosen)
    anchors = min(4, max_waypoints - len(stops))
    if anchors > 0 and len(route_points) > 2:
        total = route_points[-1][2]
        for n in range(1, anchors + 1):
            target = total * n / (anchors + 1)
            lat, lon, dist = min(route_points, key=lambda p: abs(p[2] - target))
            if all(abs(dist - s[2]) > 1.0 for s in stops):  # not next to an incident
                stops.append((lat, lon, dist, False))

    def render(items: list[tuple[float, float, float, bool]]) -> str:
        ordered = sorted(items, key=lambda s: s[2])
        if max_length is None:
            url = (
                "https://www.google.com/maps/dir/?api=1&travelmode=driving"
                f"&origin={_coord(*origin)}&destination={_coord(*destination)}"
            )
            sep = "%7C"
        else:  # compact: driving is Google's default, "|" is not escaped
            url = (
                "https://www.google.com/maps/dir/?api=1"
                f"&origin={_coord(*origin)}&destination={_coord(*destination)}"
            )
            sep = "|"
        if ordered:
            url += "&waypoints=" + sep.join(_coord(s[0], s[1]) for s in ordered)
        return url

    if max_length is not None:
        # Drop route points first, then the least severe incidents.
        while len(render(stops)) > max_length and stops:
            extras = [s for s in stops if not s[3]]
            if extras:
                stops.remove(extras[-1])
            else:
                stops.pop()  # last in severity order = least severe
    return render(stops)


# --------------------------------------------------------------------------
# Result model
# --------------------------------------------------------------------------


@dataclass
class Incident:
    """One traffic incident on the route."""

    id: str
    type: str | None
    criticality: str | None
    description: str | None
    valid_from: str | None
    valid_until: str | None
    latitude: float | None = None
    longitude: float | None = None
    distance_km: float | None = None  # distance along the route from the start
    road: str | None = None  # road name at the incident, e.g. "E40"
    place: str | None = None  # town or district, e.g. "Aalst"

    @property
    def location(self) -> str | None:
        """Short readable place: "E40, Aalst" (whatever is known)."""
        parts = [p for p in (self.road, self.place) if p]
        return ", ".join(parts) or None

    @property
    def is_roadwork(self) -> bool:
        """True for planned works (HERE type "construction")."""
        return (self.type or "").lower() == "construction"

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "criticality": self.criticality,
            "description": self.description,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "distance_km": self.distance_km,
            "location": self.location,
            "road": self.road,
            "place": self.place,
            "maps_url": (
                google_maps_place_url(self.latitude, self.longitude)
                if self.latitude is not None and self.longitude is not None
                else None
            ),
        }


@dataclass
class RouteAlternative:
    """An alternative route next to the best one."""

    label: str | None
    duration_min: float
    base_duration_min: float
    length_km: float
    incidents: list[Incident] = field(default_factory=list)

    @property
    def delay_min(self) -> float:
        return round(max(0.0, self.duration_min - self.base_duration_min), 1)


@dataclass
class RouteResult:
    """Summary of one route request."""

    duration_min: float  # with live traffic
    base_duration_min: float  # without traffic
    length_km: float
    incidents: list[Incident] = field(default_factory=list)
    # (latitude, longitude, km from start) along the route; used for map links
    route_points: list[tuple[float, float, float]] = field(
        default_factory=list, repr=False
    )
    label: str | None = None  # e.g. "via E40, E19" (only with alternatives)
    alternatives: list[RouteAlternative] = field(default_factory=list)

    @property
    def delay_min(self) -> float:
        """Extra minutes caused by traffic (never negative)."""
        return round(max(0.0, self.duration_min - self.base_duration_min), 1)

    @property
    def max_criticality(self) -> str:
        """Highest criticality over all incidents, or "none"."""
        return worst_criticality(self.incidents)

    def select(self, include_roadworks: bool) -> list[Incident]:
        """Incidents to report: all of them, or without planned roadworks."""
        if include_roadworks:
            return list(self.incidents)
        return [incident for incident in self.incidents if not incident.is_roadwork]

    @property
    def roadworks(self) -> list[Incident]:
        """Only the planned roadworks."""
        return [incident for incident in self.incidents if incident.is_roadwork]


def worst_criticality(incidents: list[Incident]) -> str:
    """Highest criticality in a list, or "none" when the list is empty."""
    if not incidents:
        return "none"
    worst = max(
        incidents,
        key=lambda i: CRITICALITY_ORDER.get((i.criticality or "").lower(), 1),
    )
    value = (worst.criticality or "low").lower()
    return value if value in CRITICALITY_ORDER else "low"


# --------------------------------------------------------------------------
# Response parsing
# --------------------------------------------------------------------------


def parse_route_response(data: dict[str, Any]) -> RouteResult:
    """Turn a Routing v8 JSON response into a RouteResult (the first route)."""
    routes = data.get("routes") or []
    if not routes:
        raise HereApiError("HERE returned no route")
    return _parse_route(routes[0])


def parse_routes_response(data: dict[str, Any]) -> RouteResult:
    """The best route (first) with its label and the alternative routes."""
    routes = data.get("routes") or []
    if not routes:
        raise HereApiError("HERE returned no route")
    best = _parse_route(routes[0])
    best.label = route_label(routes[0])
    for raw in routes[1:]:
        try:
            parsed = _parse_route(raw)
        except HereApiError:
            continue  # an unusable alternative is skipped, the best route stays
        best.alternatives.append(
            RouteAlternative(
                label=route_label(raw),
                duration_min=parsed.duration_min,
                base_duration_min=parsed.base_duration_min,
                length_km=parsed.length_km,
                incidents=parsed.incidents,
            )
        )
    return best


def route_label(route: dict[str, Any]) -> str | None:
    """Readable label from HERE's routeLabels, e.g. "via E40, E19"."""
    found: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("value"), str):
                found.append(node["value"].strip())
            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(route.get("routeLabels") or [])
    unique = [v for v in dict.fromkeys(found) if v]
    return "via " + ", ".join(unique) if unique else None


def _label_tokens(text: str | None) -> set[str]:
    cleaned = re.sub(r"(?i)\bvia\b", " ", text or "")
    return {t.strip().lower() for t in re.split(r"[,;/|]+", cleaned) if t.strip()}


def route_matches(label: str | None, wanted: str | None) -> bool | None:
    """Does a route label contain all the roads of the wanted route?

    None when either side is empty (cannot tell). "E40" matches "via E40, E19".
    """
    have, want = _label_tokens(label), _label_tokens(wanted)
    if not have or not want:
        return None
    return want <= have


def _parse_route(route: dict[str, Any]) -> RouteResult:
    """Turn one route of a Routing v8 response into a RouteResult."""
    sections = route.get("sections") or []
    if not sections:
        raise HereApiError("HERE returned a route without sections")

    total_duration = 0.0
    total_base = 0.0
    total_length = 0.0
    section_start_m = 0.0
    found: dict[str, Incident] = {}
    route_points: list[tuple[float, float, float]] = []

    for section_index, section in enumerate(sections):
        summary = section.get("summary") or {}
        duration = float(summary.get("duration", 0))
        total_duration += duration
        total_base += float(summary.get("baseDuration", duration))
        section_length = float(summary.get("length", 0))
        total_length += section_length

        polyline: list[tuple[float, float]] = []
        if section.get("polyline"):
            try:
                polyline = decode_flexible_polyline(section["polyline"])
            except ValueError as err:
                raise HereApiError(f"cannot decode route polyline: {err}") from err

        cumulative = [0.0]
        for i in range(1, len(polyline)):
            cumulative.append(cumulative[-1] + haversine_m(polyline[i - 1], polyline[i]))
        route_points.extend(
            (lat, lon, round((section_start_m + cumulative[i]) / 1000, 3))
            for i, (lat, lon) in enumerate(polyline)
        )

        raw_incidents = section.get("incidents") or []

        # Spans say where along the polyline each incident sits.
        for span in section.get("spans") or []:
            offset = span.get("offset", 0)
            for index in span.get("incidents") or []:
                if not 0 <= index < len(raw_incidents):
                    continue
                raw = raw_incidents[index]
                key = raw.get("id") or f"{section_index}-{index}"
                if key in found:
                    continue  # keep the first (nearest) span of an incident
                incident = _build_incident(key, raw)
                incident.road = _span_road(span)
                if 0 <= offset < len(polyline):
                    incident.latitude, incident.longitude = polyline[offset]
                    incident.distance_km = round(
                        (section_start_m + cumulative[offset]) / 1000, 1
                    )
                found[key] = incident

        # Incidents that no span points to: keep them, without a position.
        for index, raw in enumerate(raw_incidents):
            key = raw.get("id") or f"{section_index}-{index}"
            if key not in found:
                found[key] = _build_incident(key, raw)

        section_start_m += section_length or (cumulative[-1] if cumulative else 0.0)

    incidents = sorted(
        found.values(),
        key=lambda i: (i.distance_km is None, i.distance_km or 0.0),
    )
    return RouteResult(
        duration_min=round(total_duration / 60, 1),
        base_duration_min=round(total_base / 60, 1),
        length_km=round(total_length / 1000, 1),
        incidents=incidents,
        route_points=route_points,
    )


def _span_road(span: dict[str, Any]) -> str | None:
    """First road name of a span (spans=names), e.g. "E40"."""
    for item in span.get("names") or []:
        value = item.get("value") if isinstance(item, dict) else None
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def parse_place(data: dict[str, Any]) -> str | None:
    """Town (or district) from a HERE reverse geocode response."""
    items = data.get("items") or []
    if not items:
        return None
    address = items[0].get("address") or {}
    for key in ("city", "district", "county"):
        value = address.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _build_incident(key: str, raw: dict[str, Any]) -> Incident:
    return Incident(
        id=key,
        type=raw.get("type"),
        criticality=raw.get("criticality"),
        description=raw.get("description"),
        valid_from=raw.get("validFrom"),
        valid_until=raw.get("validUntil"),
    )


# --------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------


async def _describe_error(response: aiohttp.ClientResponse) -> str:
    """Short error text. Only HERE's code and title: never the raw body, which
    can echo the origin and destination coordinates into logs."""
    text = f"HERE returned HTTP {response.status}"
    try:
        body = await response.json()
    except (aiohttp.ClientError, ValueError):
        return text
    if isinstance(body, dict):
        details = [
            re.sub(r"[^\w .:/-]", "", str(body[key]))[:80]
            for key in ("code", "title")
            if isinstance(body.get(key), (str, int))
        ]
        if details:
            text += f" ({', '.join(details)})"
    return text


class HereRouteClient:
    """Small async client for the HERE Routing API v8."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        self._session = session
        self._api_key = api_key

    async def async_get_place(
        self, latitude: float, longitude: float, language: str = "en"
    ) -> str | None:
        """Town of a position (HERE Reverse Geocoding). None when unknown.

        Never raises: a missing place name must not break the route update.
        """
        params = {
            "at": f"{latitude},{longitude}",
            "limit": "1",
            "lang": language,
            "apiKey": self._api_key,
        }
        try:
            async with self._session.get(
                REVGEOCODE_URL,
                params=params,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as response:
                if response.status >= 400:
                    return None
                return parse_place(await response.json())
        except (asyncio.TimeoutError, aiohttp.ClientError, ValueError, AttributeError):
            return None

    async def async_get_route(
        self,
        origin: tuple[float, float],
        destination: tuple[float, float],
        alternatives: int = 0,
    ) -> RouteResult:
        """Request a car route with live traffic and its incidents.

        With alternatives > 0 HERE also returns that many other routes, and
        the routes are labelled ("via E40, E19").
        """
        params = {
            "origin": f"{origin[0]},{origin[1]}",
            "destination": f"{destination[0]},{destination[1]}",
            "transportMode": "car",
            "return": "polyline,incidents,summary",
            "spans": "incidents,names",
            "apiKey": self._api_key,
        }
        alternatives = max(0, min(int(alternatives), 6))
        if alternatives:
            params["alternatives"] = str(alternatives)
            params["return"] += ",routeLabels"
        try:
            async with self._session.get(
                ROUTING_URL,
                params=params,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as response:
                if response.status in (401, 403):
                    raise HereAuthError("HERE rejected the API key")
                if response.status == 429:
                    raise HereRateLimitError("HERE rate limit or quota reached")
                if response.status >= 400:
                    raise HereApiError(await _describe_error(response))
                data = await response.json()
        except asyncio.TimeoutError as err:
            raise HereApiError("HERE request timed out") from err
        except aiohttp.ClientError as err:
            # Do not include str(err): it can contain the request URL and API key.
            raise HereApiError(f"cannot reach HERE ({type(err).__name__})") from err
        except ValueError as err:
            raise HereApiError("HERE returned invalid JSON") from err

        try:
            return parse_routes_response(data) if alternatives else parse_route_response(data)
        except (KeyError, TypeError, ValueError, AttributeError) as err:
            raise HereApiError("HERE returned an unexpected response format") from err
