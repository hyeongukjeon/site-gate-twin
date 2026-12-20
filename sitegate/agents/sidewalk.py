"""Sidewalk agent: what has to stay open for people walking past. Rules only, no model."""
from __future__ import annotations

from sitegate.models import SidewalkReport
from sitegate.site import site


def report() -> SidewalkReport:
    s = site()
    rule, width = s["sidewalk_rule"], s["sidewalk"]["width_m"]
    left = round(width - s["bays"]["C"]["sidewalk_take_m"], 2)
    truck = 10.5  # m, length of a queued truck
    cw = s["crosswalk"]
    cap = 0
    for x, _ in s["queue"]["slots"]:  # the truck's nose is at x, its tail is behind (west)
        if x - truck < cw["x1"] and x > cw["x0"]:
            break
        cap += 1
    cap = min(cap, s["queue"]["cap"])
    return SidewalkReport(
        full_width_m=width, street_bay_left_m=left, street_bay_allowed=left >= rule["min_effective_m"],
        flagger_needed=left < width, closed_windows=[tuple(w) for w in rule["no_street_unloading"]], queue_cap=cap,
        queue_cap_reason=f"A second waiting truck would stand on the crosswalk, so {cap} may wait on the street")
