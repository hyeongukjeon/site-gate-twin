"""Every message that passes between agents. Anything that does not validate here does not reach the plan."""
from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Bay = Literal["A", "B", "C"]
Kind = Literal["mixer", "dump", "precast", "rebar"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Delivery(Strict):
    id: str
    kind: Kind
    label: str
    booked: int  # minutes after midnight
    eta: int  # best known arrival at the gate
    service: int  # minutes in the bay
    bays: list[Bay]
    crane: bool = False
    load_t: float = 0.0
    place: tuple[float, float] | None = None  # where the crane sets the load down
    batched: int | None = None  # concrete: when mixing started
    after: list[str] = Field(default_factory=list)  # deliveries that must be finished first
    # where the truck is at `now`: waiting = standing on the street, holding = at the holding area,
    # in_bay = unloading or already driving to its fixed slot
    state: Literal["booked", "waiting", "holding", "in_bay", "done"] = "booked"


class Slot(Strict):
    delivery: str
    bay: Bay
    start: int
    end: int
    hold: bool = False  # sent to the holding area instead of waiting on the street
    flagger: bool = False


class Plan(Strict):
    version: int
    now: int
    slots: list[Slot]
    solver: str = ""
    objective: float = 0.0

    def by_id(self) -> dict[str, Slot]:
        return {s.delivery: s for s in self.slots}


class CutKind(StrEnum):
    forbid_bay = "forbid_bay"  # issued by the Verifier
    lock = "lock"  # issued by the human approver: keep this delivery where it is


class Cut(Strict):
    """A constraint learned during the run. Only the Verifier and the human approver can create one."""
    id: str
    kind: CutKind
    delivery: str
    bay: Bay | None = None
    start: int | None = None
    reason: str
    by: Literal["verifier", "human"]


class Violation(Strict):
    rule: str
    deliveries: list[str]
    detail: str
    cut: Cut | None = None


class Check(Strict):
    rule: str
    ok: bool
    tested: int


class Verdict(Strict):
    ok: bool
    checks: list[Check]
    violations: list[Violation]


class VisionEvent(Strict):
    type: Literal["street_queue", "street_clear"]
    count: int
    confidence: float
    frame_id: str
    camera: str
    detections: list[int]  # indices into the stored detections of that frame
    needs_human: bool = False


class CityReport(Strict):
    road: str
    hour: int
    speed_kmh: float
    daytime_mean_kmh: float
    discouraged: list[tuple[int, int]]
    discouraged_now: bool
    hold_trip_min: int  # one way to the holding area at this hour's speed


class SidewalkReport(Strict):
    full_width_m: float
    street_bay_left_m: float
    street_bay_allowed: bool
    flagger_needed: bool
    closed_windows: list[tuple[int, int]]
    queue_cap: int
    queue_cap_reason: str


def hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"
