#!/usr/bin/env python3
"""Check what HERE returns for a route, without Home Assistant.

Usage:
    pip install aiohttp
    export HERE_API_KEY="your key"
    python3 scripts/test_route.py --origin LAT,LON --destination LAT,LON

Optional:
    --raw          also print the raw JSON response
    --save FILE    save the raw JSON response to FILE. The file contains your
                   route geometry (so, where you live): do not commit or share it

No coordinates or keys are stored in this repository on purpose: pass them
on the command line or through the environment.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import sys
from pathlib import Path

import aiohttp

API_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "here_route_incidents"
    / "api.py"
)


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


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--origin", required=True, help="LAT,LON")
    parser.add_argument("--destination", required=True, help="LAT,LON")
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
        "return": "polyline,incidents,summary",
        "spans": "incidents",
        "apiKey": api_key,
    }
    async with aiohttp.ClientSession() as session:
        async with session.get(api.ROUTING_URL, params=params) as response:
            status = response.status
            body = await response.text()

    if status != 200:
        print(f"HERE returned HTTP {status}: {body[:300]}", file=sys.stderr)
        return 1

    data = json.loads(body)
    if args.save:
        Path(args.save).write_text(json.dumps(data, indent=2))
        print(f"Raw response saved to {args.save}")
    if args.raw:
        print(json.dumps(data, indent=2))

    result = api.parse_route_response(data)
    print(f"Route length:         {result.length_km} km")
    print(f"Duration with traffic: {result.duration_min} min")
    print(f"Duration without:      {result.base_duration_min} min")
    print(f"Traffic delay:         {result.delay_min} min")
    reported = result.select(include_roadworks=False)
    print(f"Incidents on route:    {len(reported)} (without roadworks)")
    print(f"Roadworks on route:    {len(result.roadworks)}")
    print(f"Worst severity:        {api.worst_criticality(reported)} (without roadworks)")
    for incident in result.incidents:
        where = (
            f"{incident.distance_km} km from start"
            if incident.distance_km is not None
            else "position unknown"
        )
        kind = "roadwork" if incident.is_roadwork else "INCIDENT"
        print(
            f"  - {kind} [{incident.criticality}] {incident.type}: "
            f"{incident.description} ({where}, until {incident.valid_until})"
        )
    if not reported:
        print("  (no incidents right now. That can be normal: try again during rush hour.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
