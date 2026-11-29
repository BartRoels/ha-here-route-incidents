#!/usr/bin/env python3
"""Check whether HERE returns useful alternative routes for your route.

Makes ONE request to HERE (one transaction, plus whatever HERE counts for the
extra routes: compare your HERE usage dashboard before and after, once).

Usage:
    pip install aiohttp
    export HERE_API_KEY="your key"
    python3 scripts/test_alternatives.py --origin LAT,LON --destination LAT,LON

Optional:
    --alternatives N   alternative routes to ask for besides the best one
                       (0-6, default 2)
    --raw              also print the raw JSON response
    --save FILE        save the raw JSON to FILE. It contains your route
                       geometry (so, where you live): do not commit or share it

For every route it prints the label (the roads HERE names it after), the
travel time with traffic, the delay, the incidents on it, and how much of it
is the same road as the best route. If every alternative is practically the
same road, alternatives are not worth enabling for your commute.

No coordinates or keys are stored in this repository on purpose.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

import aiohttp

API_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "here_route_incidents"
    / "api.py"
)
SAME_ROAD_M = 60.0  # a point within this distance of the other route is "the same road"


def load_api():
    """Load api.py directly, so Home Assistant is not needed."""
    spec = importlib.util.spec_from_file_location("here_api", API_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["here_api"] = module
    spec.loader.exec_module(module)
    return module


def parse_point(text: str) -> tuple[float, float]:
    lat, lon = (float(part) for part in text.split(","))
    return lat, lon


def label_of(route: dict[str, Any]) -> str:
    """Readable label from HERE's routeLabels (names and route numbers)."""
    found: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("value"), str):
                found.append(node["value"])
            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(route.get("routeLabels") or [])
    unique = list(dict.fromkeys(found))
    return "via " + ", ".join(unique) if unique else "(no label)"


def shared_percent(api, points: list, other: list) -> float:
    """Share of `points` that lies on the same road as the `other` route."""
    if not points or not other:
        return 0.0
    # Compare against a thinned copy of the other route to stay fast.
    step = max(1, len(other) // 400)
    reference = [(lat, lon) for lat, lon, _ in other[::step]]
    near = 0
    sample = points[:: max(1, len(points) // 200)]
    for lat, lon, _ in sample:
        if any(api.haversine_m((lat, lon), ref) <= SAME_ROAD_M for ref in reference):
            near += 1
    return 100.0 * near / len(sample)


def summarize(api, data: dict[str, Any]) -> list[dict[str, Any]]:
    """One summary per route in a Routing v8 response (best route first)."""
    rows = []
    best_points: list = []
    for index, route in enumerate(data.get("routes") or []):
        result = api.parse_route_response({"routes": [route]})
        if index == 0:
            best_points = result.route_points
        reported = result.select(include_roadworks=False)
        rows.append(
            {
                "index": index,
                "label": label_of(route),
                "duration_min": result.duration_min,
                "delay_min": result.delay_min,
                "length_km": result.length_km,
                "incidents": len(reported),
                "roadworks": len(result.roadworks),
                "same_road_percent": (
                    100.0 if index == 0
                    else round(shared_percent(api, result.route_points, best_points))
                ),
            }
        )
    return rows


def print_report(rows: list[dict[str, Any]]) -> None:
    if not rows:
        print("HERE returned no route.")
        return
    best = rows[0]
    print(f"HERE returned {len(rows)} route(s). The first one is HERE's best route.\n")
    for row in rows:
        name = "Best route" if row["index"] == 0 else f"Alternative {row['index']}"
        diff = ""
        if row["index"] > 0:
            minutes = round(row["duration_min"] - best["duration_min"], 1)
            diff = f"  ({minutes:+} min vs best)"
        print(f"{name}: {row['label']}")
        print(f"  travel time {row['duration_min']} min{diff}, delay {row['delay_min']} min, {row['length_km']} km")
        print(f"  incidents {row['incidents']}, roadworks {row['roadworks']}")
        if row["index"] > 0:
            print(f"  {row['same_road_percent']}% of it follows the same roads as the best route")
    if len(rows) == 1:
        print("\nOnly one route: HERE found no alternative for this trip.")
    elif all(r["same_road_percent"] >= 90 for r in rows[1:]):
        print("\nAll alternatives are almost the same road: not worth enabling for this route.")
    else:
        print("\nThe alternatives follow different roads: they can be useful for this route.")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--origin", required=True, help="LAT,LON")
    parser.add_argument("--destination", required=True, help="LAT,LON")
    parser.add_argument("--alternatives", type=int, default=2, choices=range(0, 7))
    parser.add_argument("--raw", action="store_true", help="print raw JSON too")
    parser.add_argument("--save", metavar="FILE", help="save raw JSON to FILE")
    args = parser.parse_args()

    api_key = os.environ.get("HERE_API_KEY")
    if not api_key:
        print("Set the HERE_API_KEY environment variable first.", file=sys.stderr)
        return 2

    api = load_api()
    origin, destination = parse_point(args.origin), parse_point(args.destination)
    params = {
        "origin": f"{origin[0]},{origin[1]}",
        "destination": f"{destination[0]},{destination[1]}",
        "transportMode": "car",
        "return": "polyline,incidents,summary,routeLabels",
        "spans": "incidents",
        "alternatives": str(args.alternatives),
        "apiKey": api_key,
    }
    async with aiohttp.ClientSession() as session:
        async with session.get(api.ROUTING_URL, params=params) as response:
            status = response.status
            body = await response.text()

    if status != 200:
        # Do not print the body: it can echo your coordinates.
        print(f"HERE returned HTTP {status}.", file=sys.stderr)
        return 1

    data = json.loads(body)
    if args.save:
        Path(args.save).write_text(json.dumps(data, indent=2))
        print(f"Raw response saved to {args.save}\n")
    if args.raw:
        print(json.dumps(data, indent=2))
    print_report(summarize(api, data))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
