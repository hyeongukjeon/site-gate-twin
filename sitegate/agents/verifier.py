"""Verifier agent: plain code that checks a finished plan against every hard rule, and every camera claim
against the stored detections. It shares no code with the Scheduler, so a bug there does not hide here."""
from __future__ import annotations

import math

from sitegate.evidence import recount
from sitegate.models import Check, Cut, CutKind, Delivery, Plan, Verdict, Violation, VisionEvent, hhmm
from sitegate.site import crane_capacity, lift_radius, road_profile, site

GRACE = 5
MIN_CONFIDENCE = 0.5
OPEN = ("booked", "waiting", "holding")  # slots that can still change


def _trip(minute: int) -> int:
    v = road_profile()["speed_kmh"][min(max(minute, 0) // 60, 23)]
    return math.ceil(site()["holding"]["distance_km"] / v * 60)


def check_plan(plan: Plan, deliveries: list[Delivery]) -> Verdict:
    s = site()
    by = {d.id: d for d in deliveries}
    bad: list[Violation] = []
    tested: dict[str, int] = {}

    def seen(rule: str, n: int = 1):
        tested[rule] = tested.get(rule, 0) + n

    def fail(rule: str, ids: list[str], detail: str, cut: Cut | None = None):
        bad.append(Violation(rule=rule, deliveries=ids, detail=detail, cut=cut))

    # every delivery exactly once, on a known bay it may use, for its full unloading time
    ids = [x.delivery for x in plan.slots]
    seen("complete", len(by))
    for i in sorted(set(by) - set(ids)):
        fail("complete", [i], f"{i} is missing from the plan")
    for i in sorted({i for i in ids if ids.count(i) > 1} | (set(ids) - set(by))):
        fail("complete", [i], f"{i} is duplicated or unknown")
    slots = [x for x in plan.slots if x.delivery in by]
    live = [x for x in slots if by[x.delivery].state in OPEN]
    # time to clear the street is granted only when it is already over the limit, or every replan would buy more
    grace = GRACE if sum(d.state == "waiting" for d in deliveries) > s["queue"]["cap"] else 0

    for x in slots:
        d = by[x.delivery]
        seen("bay_fit")
        if x.bay not in d.bays:
            fail("bay_fit", [d.id], f"{d.id} cannot unload in bay {x.bay}")
        if x.end - x.start != d.service:
            fail("bay_fit", [d.id], f"{d.id} gets {x.end - x.start} min, needs {d.service}")

    # timing: a truck cannot unload before it is here, or before it can be back from the holding area
    gate = s["gate"]["pass_min"]
    for x in slots:
        if by[x.delivery].state not in OPEN and x.start < by[x.delivery].eta + gate:
            fail("timing", [x.delivery], f"{x.delivery} is recorded as unloading at {hhmm(x.start)}, before it arrived")
    for x in live:
        d = by[x.delivery]
        seen("timing")
        q0 = plan.now + grace if d.state == "waiting" else max(d.eta, plan.now)
        here = (plan.now if d.state == "waiting" else q0) + gate
        if x.hold:
            here = q0 + gate + _trip(q0) * (2 if d.state == "waiting" else 1)
        if d.state == "holding" and not x.hold:
            fail("timing", [d.id], f"{d.id} is at the holding area, the plan says it is on the street")
        if x.start < here:
            fail("timing", [d.id], f"{d.id} starts {hhmm(x.start)} but cannot be at the bay before {hhmm(here)}")
        if x.start < s["day"]["open"] or x.end > s["day"]["close"]:
            fail("timing", [d.id], f"{d.id} runs outside working hours")

    # one truck per bay, with time to swap
    for i, a in enumerate(slots):
        for b in slots[i + 1:]:
            if a.bay == b.bay:
                seen("bay_overlap")
                first, second = sorted((a, b), key=lambda x: x.start)
                if second.start < first.end + s["changeover_min"]:
                    fail("bay_overlap", [first.delivery, second.delivery], f"{second.delivery} enters bay {a.bay} at {hhmm(second.start)}, {first.delivery} clears it at {hhmm(first.end + s['changeover_min'])}")

    # crane: one hook, and the load chart at the real radius
    lifts = [x for x in slots if by[x.delivery].crane]
    for i, a in enumerate(lifts):
        for b in lifts[i + 1:]:
            seen("crane_hook")
            if a.start < b.end and b.start < a.end:
                fail("crane_hook", [a.delivery, b.delivery], f"{a.delivery} and {b.delivery} need the crane at the same time")
    for x in lifts:
        d = by[x.delivery]
        seen("crane_load")
        r = lift_radius(x.bay, d.place)
        cap = crane_capacity(r)
        if d.load_t > cap:
            fail("crane_load", [d.id], f"{d.id} weighs {d.load_t:g} t, the crane lifts {cap:.1f} t at {r:.1f} m (bay {x.bay})",
                 Cut(id=f"cut-{d.id}-{x.bay}", kind=CutKind.forbid_bay, delivery=d.id, bay=x.bay, by="verifier",
                     reason=f"{d.load_t:g} t is over the {cap:.1f} t limit at {r:.1f} m"))

    # sidewalk
    rule = s["sidewalk_rule"]
    for x in slots:
        b = s["bays"][x.bay]
        if b["side"] != "street":
            continue
        seen("sidewalk")
        left = s["sidewalk"]["width_m"] - b["sidewalk_take_m"]
        if left < rule["min_effective_m"]:
            fail("sidewalk", [x.delivery], f"Only {left:.1f} m of sidewalk is left, {rule['min_effective_m']} m is the minimum")
        if not x.flagger:
            fail("sidewalk", [x.delivery], f"{x.delivery} unloads at the street without a flagger")
        if by[x.delivery].state in OPEN:
            for a, z in rule["no_street_unloading"]:
                if x.start < z and a < x.end:
                    fail("sidewalk", [x.delivery], f"{x.delivery} unloads at the street during {hhmm(a)}-{hhmm(z)}")

    # street queue: count waiting trucks minute by minute
    cap = s["queue"]["cap"]
    load: dict[int, list[str]] = {}
    for x in live:
        d = by[x.delivery]
        seen("street_queue")
        if x.hold:
            continue
        q0 = plan.now + grace if d.state == "waiting" else max(d.eta, plan.now)
        for t in range(q0, x.start - gate):
            load.setdefault(t, []).append(d.id)
    over = {t: v for t, v in load.items() if len(v) > cap}
    if over:
        t = min(over)
        fail("street_queue", sorted({i for v in over.values() for i in v}), f"{len(over[t])} trucks wait on the street at {hhmm(t)}, {cap} may")

    # work order and concrete age
    pos = {x.delivery: x for x in slots}
    for x in live:
        d = by[x.delivery]
        for p in d.after:
            if p in pos:
                seen("work_order")
                if x.start < pos[p].end:
                    fail("work_order", [p, d.id], f"{d.id} starts {hhmm(x.start)} before {p} is finished at {hhmm(pos[p].end)}")
        if d.batched is not None:
            seen("concrete_age")
            age = x.end - d.batched
            if age > s["concrete_rule"]["max_age_min"]:
                fail("concrete_age", [d.id], f"{d.id} would be {age} min old when placed, {s['concrete_rule']['max_age_min']} is the limit")

    failed = {v.rule for v in bad}
    return Verdict(ok=not bad, checks=[Check(rule=r, ok=r not in failed, tested=n) for r, n in tested.items()], violations=bad)


def check_vision(ev: VisionEvent) -> Verdict:
    """A camera claim counts only if its frame exists and the stored detections, counted again here, agree."""
    bad: list[Violation] = []
    got = recount(ev.frame_id)
    if got is None:
        bad.append(Violation(rule="evidence", deliveries=[], detail=f"No stored frame {ev.frame_id!r} behind the claim"))
    else:
        if sorted(got) != sorted(ev.detections) or len(got) != ev.count:
            bad.append(Violation(rule="evidence", deliveries=[], detail=f"Claim says {ev.count} trucks in the queue zone, the frame has {len(got)}"))
        if ev.confidence < MIN_CONFIDENCE and not ev.needs_human:
            bad.append(Violation(rule="evidence", deliveries=[], detail=f"Confidence {ev.confidence:.2f} is below {MIN_CONFIDENCE} and nobody was asked to look"))
    return Verdict(ok=not bad, checks=[Check(rule="evidence", ok=not bad, tested=1)], violations=bad)
