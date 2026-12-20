"""Stored camera evidence: data/frames/<id>.json holds the detections, <id>.jpg the blurred frame."""
from __future__ import annotations

import json
import re

from sitegate.site import ROOT

FRAMES = ROOT / "data" / "frames"


def load(frame_id: str) -> dict | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", frame_id):
        return None
    p = FRAMES / f"{frame_id}.json"
    if not p.exists() or not p.with_suffix(".jpg").exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def inside(x: float, y: float, poly: list[list[float]]) -> bool:
    hit = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def recount(frame_id: str) -> list[int] | None:
    """Indices of trucks whose wheels (bottom centre of the box) stand in the queue zone."""
    f = load(frame_id)
    if f is None:
        return None
    return [i for i, d in enumerate(f["detections"])  # the threshold is the one the detector was evaluated with
            if d["cls"] == "truck" and d["score"] >= f["threshold"] and inside((d["box"][0] + d["box"][2]) / 2, d["box"][3], f["queue_zone"])]
