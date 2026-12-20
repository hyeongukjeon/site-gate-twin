"""Gate Vision agent: reads one gate camera frame and says how many trucks stand in the queue zone.

The heavy models (fine-tuned D-FINE detector, SAM 3 masks) ran beforehand on a GPU; their output is stored
next to the frame. Here the agent turns it into a claim that names its evidence.
"""
from __future__ import annotations

from sitegate import evidence
from sitegate.models import VisionEvent

SURE = 0.5


def look(frame_id: str) -> VisionEvent:
    f = evidence.load(frame_id)
    if f is None:
        raise FileNotFoundError(f"no stored frame {frame_id}")
    idx = evidence.recount(frame_id)
    conf = min((f["detections"][i]["score"] for i in idx), default=1.0)
    return VisionEvent(type="street_queue" if idx else "street_clear", count=len(idx), confidence=round(conf, 3), frame_id=frame_id,
                       camera=f["camera"], detections=idx, needs_human=conf < SURE)
