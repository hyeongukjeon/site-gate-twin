"""City agent: what the public road outside is doing, from measured speeds."""
from __future__ import annotations

import math

from sitegate.models import CityReport
from sitegate.site import road_profile, site

SLOW = 0.8  # an hour is discouraged when its speed is below this share of the 07-18h mean


def daytime_mean() -> float:
    v = road_profile()["speed_kmh"][7:18]
    return sum(v) / len(v)


def discouraged() -> list[tuple[int, int]]:
    v, mean = road_profile()["speed_kmh"], daytime_mean()
    out: list[tuple[int, int]] = []
    for h in range(7, 18):
        if v[h] < SLOW * mean:
            if out and out[-1][1] == h * 60:
                out[-1] = (out[-1][0], (h + 1) * 60)
            else:
                out.append((h * 60, (h + 1) * 60))
    return out


def hold_trip(minute: int) -> int:
    """One-way drive to the holding area at that hour's measured speed."""
    h = min(max(minute // 60, 0), 23)
    return math.ceil(site()["holding"]["distance_km"] / road_profile()["speed_kmh"][h] * 60)


def report(now: int) -> CityReport:
    p = road_profile()
    h = now // 60
    win = discouraged()
    return CityReport(road=f"{p['road']}, {p['from']} to {p['to']}", hour=h, speed_kmh=round(p["speed_kmh"][h], 1),
                      daytime_mean_kmh=round(daytime_mean(), 1), discouraged=win,
                      discouraged_now=any(a <= now < b for a, b in win), hold_trip_min=hold_trip(now))
