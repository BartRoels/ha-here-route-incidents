"""The alternatives test script, tested on a synthetic HERE response."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import test_api as t

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "test_alternatives.py"
spec = importlib.util.spec_from_file_location("test_alternatives", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
api = script.load_api()


def _line(dlon: float = 0.001, off: float = 0.0, n: int = 60):
    return [(50.0 + i * 0.001 + off, 4.0 + i * dlon) for i in range(n)]


def _route(points, duration, base, labels):
    return {
        "sections": [
            {
                "summary": {"duration": duration, "baseDuration": base, "length": 50000},
                "polyline": t.encode_polyline(points),
            }
        ],
        "routeLabels": [{"name": {"value": v, "language": "en"}} for v in labels],
    }


def test_label_from_route_labels():
    assert script.label_of(_route(_line(), 1, 1, ["Ring", "E40"])) == "via Ring, E40"
    assert script.label_of({}) == "(no label)"


def test_same_road_alternative_and_different_road_alternative():
    data = {
        "routes": [
            _route(_line(), 2400, 2100, ["E40"]),
            _route(_line(off=0.00002), 2520, 2100, ["E40"]),
            _route(_line(dlon=0.0003), 2700, 2200, ["N9"]),
        ]
    }
    rows = script.summarize(api, data)
    assert [r["label"] for r in rows] == ["via E40", "via E40", "via N9"]
    assert rows[1]["same_road_percent"] >= 90
    assert rows[2]["same_road_percent"] < 50
    assert rows[0]["delay_min"] == 5.0


def test_report_handles_no_routes(capsys):
    script.print_report([])
    assert "no route" in capsys.readouterr().out
