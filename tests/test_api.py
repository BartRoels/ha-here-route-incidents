"""Tests for the HERE client logic (no Home Assistant needed)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

API_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "here_route_incidents"
    / "api.py"
)
spec = importlib.util.spec_from_file_location("here_api", API_PATH)
api = importlib.util.module_from_spec(spec)
sys.modules["here_api"] = api
spec.loader.exec_module(api)

ALPHABET = api._ALPHABET


def _encode_unsigned(value: int) -> str:
    out = ""
    while value > 0x1F:
        out += ALPHABET[(value & 0x1F) | 0x20]
        value >>= 5
    return out + ALPHABET[value]


def _encode_signed(value: int) -> str:
    value <<= 1
    if value < 0:
        value = ~value
    return _encode_unsigned(value)


def encode_polyline(points: list[tuple[float, float]], precision: int = 5) -> str:
    """Minimal 2D flexible polyline encoder, used to build test fixtures."""
    factor = 10**precision
    out = _encode_unsigned(1) + _encode_unsigned(precision)
    last_lat = last_lon = 0
    for lat, lon in points:
        ilat, ilon = round(lat * factor), round(lon * factor)
        out += _encode_signed(ilat - last_lat) + _encode_signed(ilon - last_lon)
        last_lat, last_lon = ilat, ilon
    return out


def test_decode_reference_vector():
    # Example from the HERE flexible polyline specification.
    decoded = api.decode_flexible_polyline("BFoz5xJ67i1B1B7PzIhaxL7Y")
    assert decoded == [
        (50.10228, 8.69821),
        (50.10201, 8.69567),
        (50.10063, 8.69150),
        (50.09878, 8.68752),
    ]


def test_encode_decode_roundtrip():
    points = [(51.0, 3.8), (51.01, 3.81), (50.99, 3.79), (50.9, 4.4)]
    assert api.decode_flexible_polyline(encode_polyline(points)) == points


def test_decode_rejects_garbage():
    with pytest.raises(ValueError):
        api.decode_flexible_polyline("!!!")
    with pytest.raises(ValueError):
        api.decode_flexible_polyline("")


def _response():
    # Section 1: 5 points, 0.01 degree latitude apart (about 1.11 km each).
    section1 = [(51.00 + i * 0.01, 3.80) for i in range(5)]
    # Section 2 continues from the end of section 1.
    section2 = [(51.04 + i * 0.01, 3.80) for i in range(4)]
    return {
        "routes": [
            {
                "id": "r1",
                "sections": [
                    {
                        "summary": {"duration": 1800, "baseDuration": 1500, "length": 4450},
                        "polyline": encode_polyline(section1),
                        "spans": [
                            {"offset": 0},
                            {"offset": 3, "incidents": [0]},
                        ],
                        "incidents": [
                            {
                                "id": "inc-1",
                                "type": "accident",
                                "criticality": "major",
                                "description": "Accident",
                                "validFrom": "2026-11-29T14:00:00Z",
                                "validUntil": "2026-11-29T16:00:00Z",
                            }
                        ],
                    },
                    {
                        "summary": {"duration": 600, "baseDuration": 540, "length": 3340},
                        "polyline": encode_polyline(section2),
                        "spans": [
                            # Same incident id again: must not be counted twice.
                            {"offset": 0, "incidents": [0]},
                            {"offset": 2, "incidents": [1]},
                        ],
                        "incidents": [
                            {"id": "inc-1", "type": "accident", "criticality": "major"},
                            {"id": "inc-2", "type": "construction", "criticality": "critical"},
                        ],
                    },
                ],
            }
        ]
    }


def test_parse_route_totals_and_delay():
    result = api.parse_route_response(_response())
    assert result.duration_min == 40.0
    assert result.base_duration_min == 34.0
    assert result.delay_min == 6.0
    assert result.length_km == 7.8


def test_parse_incidents_deduplicated_and_ordered():
    result = api.parse_route_response(_response())
    assert [i.id for i in result.incidents] == ["inc-1", "inc-2"]
    first, second = result.incidents
    assert first.latitude == pytest.approx(51.03)
    assert first.distance_km == pytest.approx(3.3, abs=0.1)
    # Second section starts after the first section's 4.45 km, offset 2 = ~2.2 km.
    assert second.distance_km == pytest.approx(6.7, abs=0.2)
    assert result.max_criticality == "critical"


def test_incident_without_span_is_kept_without_position():
    data = _response()
    data["routes"][0]["sections"][0]["incidents"].append(
        {"id": "inc-3", "type": "roadClosure", "criticality": "minor"}
    )
    result = api.parse_route_response(data)
    last = result.incidents[-1]
    assert last.id == "inc-3"
    assert last.distance_km is None and last.latitude is None


def test_no_incidents_gives_none_severity():
    data = _response()
    for section in data["routes"][0]["sections"]:
        section["spans"] = []
        section["incidents"] = []
    result = api.parse_route_response(data)
    assert result.incidents == []
    assert result.max_criticality == "none"


def test_negative_delay_is_clamped():
    result = api.RouteResult(duration_min=10, base_duration_min=12, length_km=5)
    assert result.delay_min == 0.0


def test_empty_response_raises():
    with pytest.raises(api.HereApiError):
        api.parse_route_response({"routes": []})


def test_roadworks_are_separated_from_incidents():
    data = _response()
    # inc-1 is an accident, inc-2 is construction in the fixture; make inc-2 a roadwork.
    data["routes"][0]["sections"][1]["incidents"][1]["type"] = "construction"
    result = api.parse_route_response(data)
    assert [i.id for i in result.roadworks] == ["inc-2"]
    assert [i.id for i in result.select(include_roadworks=False)] == ["inc-1"]
    assert [i.id for i in result.select(include_roadworks=True)] == ["inc-1", "inc-2"]
    assert api.worst_criticality(result.select(include_roadworks=False)) == "major"
    assert api.worst_criticality([]) == "none"


def test_only_roadworks_means_no_reported_incidents():
    data = _response()
    for section in data["routes"][0]["sections"]:
        for incident in section["incidents"]:
            incident["type"] = "construction"
    result = api.parse_route_response(data)
    assert result.select(include_roadworks=False) == []
    assert len(result.roadworks) == 2


def test_delay_is_rounded():
    result = api.RouteResult(duration_min=60.9, base_duration_min=55.3, length_km=1)
    assert result.delay_min == 5.6


class _FakeResponse:
    def __init__(self, status=200, json_data=None, json_error=None, text=""):
        self.status = status
        self._json = json_data
        self._json_error = json_error
        self._text = text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self):
        if self._json_error:
            raise self._json_error
        return self._json

    async def text(self):
        return self._text


class _FakeSession:
    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error

    def get(self, url, params=None, timeout=None):
        if self._error:
            raise self._error
        return self._response


def _run(coro):
    import asyncio

    return asyncio.run(coro)


def _client(session):
    return api.HereRouteClient(session, "SECRET-KEY-123")


def test_client_maps_401_to_auth_error():
    session = _FakeSession(_FakeResponse(status=401))
    with pytest.raises(api.HereAuthError):
        _run(_client(session).async_get_route((1, 1), (2, 2)))


def test_client_maps_429_to_rate_limit():
    session = _FakeSession(_FakeResponse(status=429))
    with pytest.raises(api.HereRateLimitError):
        _run(_client(session).async_get_route((1, 1), (2, 2)))


def test_client_invalid_json_is_wrapped():
    session = _FakeSession(_FakeResponse(json_error=ValueError("boom")))
    with pytest.raises(api.HereApiError):
        _run(_client(session).async_get_route((1, 1), (2, 2)))


def test_client_unexpected_structure_is_wrapped():
    session = _FakeSession(_FakeResponse(json_data={"routes": [{"sections": ["x"]}]}))
    with pytest.raises(api.HereApiError):
        _run(_client(session).async_get_route((1, 1), (2, 2)))


def test_client_network_error_does_not_leak_the_api_key():
    import aiohttp

    session = _FakeSession(
        error=aiohttp.ClientConnectionError(
            "Cannot connect to https://router.hereapi.com/v8/routes?apiKey=SECRET-KEY-123"
        )
    )
    with pytest.raises(api.HereApiError) as excinfo:
        _run(_client(session).async_get_route((1, 1), (2, 2)))
    assert "SECRET-KEY-123" not in str(excinfo.value)
    assert "apiKey" not in str(excinfo.value)


def test_http_error_never_contains_coordinates():
    """A 400 body that echoes the coordinates must not end up in the message."""
    from unittest.mock import AsyncMock, MagicMock

    body = {
        "title": "Malformed request",
        "code": "E605001",
        "cause": "Invalid origin 51.12345,3.98765",
    }
    response = MagicMock()
    response.status = 400
    response.json = AsyncMock(return_value=body)
    response.text = AsyncMock(return_value=str(body))
    response.__aenter__ = AsyncMock(return_value=response)
    response.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.get = MagicMock(return_value=response)

    client = api.HereRouteClient(session, "SECRETKEY")
    with pytest.raises(api.HereApiError) as err:
        _run(client.async_get_route((51.12345, 3.98765), (50.1, 4.1)))
    message = str(err.value)
    assert "51.12345" not in message
    assert "3.98765" not in message
    assert "SECRETKEY" not in message
    assert "400" in message and "E605001" in message


# --------------------------------------------------------------------------
# Google Maps links
# --------------------------------------------------------------------------


def _incident(lat, lon, dist, crit="major", typ="accident"):
    return api.Incident(
        id=f"i{dist}", type=typ, criticality=crit, description="x",
        valid_from=None, valid_until=None, latitude=lat, longitude=lon, distance_km=dist,
    )


def _points(n=50, length_km=50.0):
    return [(50.0 + i * 0.001, 4.0 + i * 0.001, round(length_km * i / (n - 1), 3)) for i in range(n)]


def test_place_url():
    assert api.google_maps_place_url(50.12345678, 4.5) == (
        "https://www.google.com/maps/search/?api=1&query=50.12346,4.50000"
    )


def test_incident_dict_has_maps_url_only_with_position():
    assert "query=50.00000,4.00000" in _incident(50.0, 4.0, 1.0).as_dict()["maps_url"]
    inc = api.Incident("x", None, None, None, None, None)
    assert inc.as_dict()["maps_url"] is None


def test_route_url_without_incidents_has_anchor_waypoints():
    url = api.google_maps_route_url((50.0, 4.0), (50.1, 4.1), _points(), [])
    assert url.startswith("https://www.google.com/maps/dir/?api=1&travelmode=driving&origin=50.00000,4.00000&destination=50.10000,4.10000")
    assert url.count("%7C") == 3  # 4 anchors


def test_route_url_includes_incidents_in_route_order_and_caps_waypoints():
    incs = [_incident(50.03, 4.03, 30.0), _incident(50.01, 4.01, 10.0, "critical")]
    url = api.google_maps_route_url((50.0, 4.0), (50.1, 4.1), _points(), incs)
    waypoints = url.split("&waypoints=")[1].split("%7C")
    assert waypoints.index("50.01000,4.01000") < waypoints.index("50.03000,4.03000")
    many = [_incident(50.0 + i / 100, 4.0, float(i)) for i in range(12)]
    url = api.google_maps_route_url((50.0, 4.0), (50.2, 4.2), _points(), many)
    assert len(url.split("&waypoints=")[1].split("%7C")) <= 9


def test_route_points_are_collected_from_the_response():
    section = {
        "summary": {"duration": 600, "baseDuration": 500, "length": 1000},
        "polyline": encode_polyline([(50.0, 4.0), (50.001, 4.001), (50.002, 4.002)]),
    }
    result = api.parse_route_response({"routes": [{"sections": [section]}]})
    assert len(result.route_points) == 3
    assert result.route_points[0][2] == 0.0 and result.route_points[-1][2] > 0


def test_route_url_fits_state_limit_and_keeps_severe_incidents():
    incs = [
        _incident(50.0 + i / 50, 4.0 + i / 50, float(i + 2), "critical" if i == 0 else "low")
        for i in range(8)
    ]
    url = api.google_maps_route_url(
        (50.12345, 4.12345), (50.54321, 4.54321), _points(), incs, max_length=255
    )
    assert len(url) <= 255
    assert "%7C" not in url and "travelmode" not in url
    assert "waypoints=50.00000,4.00000" in url or "50.00000,4.00000" in url  # critical one kept


def test_route_url_without_limit_is_unchanged_format():
    url = api.google_maps_route_url((50.0, 4.0), (50.1, 4.1), _points(), [])
    assert "travelmode=driving" in url and "%7C" in url


def _alt_route(label_values, duration, base=None):
    pts = [(51.0, 3.7), (51.01, 3.71)]
    return {
        "routeLabels": [{"name": {"value": v}} for v in label_values],
        "sections": [
            {
                "summary": {
                    "duration": duration,
                    "baseDuration": base or duration,
                    "length": 5000,
                },
                "polyline": encode_polyline(pts),
                "spans": [],
            }
        ],
    }


def test_route_label_and_matching():
    assert api.route_label(_alt_route(["E40", "E19"], 600)) == "via E40, E19"
    assert api.route_label({}) is None
    assert api.route_matches("via E40, E19", "E40") is True
    assert api.route_matches("via E17, E19", "E40") is False
    assert api.route_matches("via E40, E19", "e19, E40") is True
    assert api.route_matches(None, "E40") is None
    assert api.route_matches("via E40", "") is None


def test_parse_routes_response_best_and_alternatives():
    data = {
        "routes": [
            _alt_route(["E40", "E19"], 3500),
            _alt_route(["E17", "E19"], 3800),
            {"sections": []},  # unusable alternative is skipped
        ]
    }
    result = api.parse_routes_response(data)
    assert result.label == "via E40, E19"
    assert len(result.alternatives) == 1
    alt = result.alternatives[0]
    assert alt.label == "via E17, E19"
    assert round(alt.duration_min - result.duration_min, 1) == 5.0


def test_client_requests_alternatives_only_when_asked():
    seen = {}

    class Session(_FakeSession):
        def get(self, url, params=None, timeout=None):
            seen.update(params)
            return self._response

    resp = _FakeResponse(json_data={"routes": [_alt_route(["E40"], 600)]})
    _run(_client(Session(resp)).async_get_route((51.0, 3.7), (51.1, 3.8)))
    assert "alternatives" not in seen and "routeLabels" not in seen["return"]
    _run(_client(Session(resp)).async_get_route((51.0, 3.7), (51.1, 3.8), 2))
    assert seen["alternatives"] == "2" and "routeLabels" in seen["return"]


def test_span_road_and_location():
    span = {"names": [{"value": " E40 ", "language": "nl"}]}
    assert api._span_road(span) == "E40"
    assert api._span_road({}) is None
    inc = api.Incident("1", "accident", "major", None, None, None, road="E40", place="Aalst")
    assert inc.location == "E40, Aalst"
    assert inc.as_dict()["place"] == "Aalst"
    assert api.Incident("2", None, None, None, None, None).location is None


def test_parse_place_prefers_city():
    assert api.parse_place({"items": [{"address": {"city": "Aalst", "district": "X"}}]}) == "Aalst"
    assert api.parse_place({"items": [{"address": {"district": "Erembodegem"}}]}) == "Erembodegem"
    assert api.parse_place({"items": []}) is None


def test_incident_road_comes_from_span_names():
    data = _response()
    for sec in data["routes"][0]["sections"]:
        for span in sec["spans"]:
            span["names"] = [{"value": "E40"}]
    result = api.parse_route_response(data)
    assert all(i.road == "E40" for i in result.incidents if i.distance_km is not None)


def test_get_place_never_raises():
    import aiohttp

    class Session(_FakeSession):
        pass

    ok = _FakeResponse(json_data={"items": [{"address": {"city": "Gent"}}]})
    assert _run(_client(Session(ok)).async_get_place(51.0, 3.7)) == "Gent"
    assert _run(_client(Session(_FakeResponse(status=500))).async_get_place(51.0, 3.7)) is None
    err = Session(error=aiohttp.ClientError("boom SECRET-KEY-123"))
    assert _run(_client(err).async_get_place(51.0, 3.7)) is None
