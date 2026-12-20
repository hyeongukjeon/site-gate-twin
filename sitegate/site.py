from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "data" / "sim"


@lru_cache
def site() -> dict:
    return json.loads((SIM / "site.json").read_text(encoding="utf-8"))


@lru_cache
def road_profile() -> dict:
    return json.loads((SIM / "road_profile.json").read_text(encoding="utf-8"))


def crane_capacity(radius: float) -> float:
    """Load chart, linear between points. Beyond the jib nothing can be lifted."""
    c = site()["crane"]
    chart = c["chart"]
    if radius > c["jib_m"]:
        return 0.0
    if radius <= chart[0][0]:
        return chart[0][1]
    for (r0, t0), (r1, t1) in zip(chart, chart[1:]):
        if radius <= r1:
            return t0 + (t1 - t0) * (radius - r0) / (r1 - r0)
    return chart[-1][1]


def lift_radius(bay: str, place: tuple[float, float] | None) -> float:
    """The larger of the pick-up and set-down radius decides the lift."""
    s = site()
    cx, cy = s["crane"]["x"], s["crane"]["y"]
    b = s["bays"][bay]
    r = math.hypot(b["x"] - cx, b["y"] - cy)
    return max(r, math.hypot(place[0] - cx, place[1] - cy)) if place else r
