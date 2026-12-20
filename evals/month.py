"""Thirty simulated working days: Site Gate Twin against two ways of working without it.

first_come      trucks are served in order of arrival, in the first bay that fits. They wait on the street.
phone_ahead     the same, but when a truck is already waiting on the street the next one is phoned and sent to
                the holding area. This is what a careful gate manager does today, so it is the fair comparison.
site_gate_twin  the Scheduler and Verifier loop, run again each time a truck's arrival becomes known.

All three see the same trucks, the same delays and the same seed. An arrival becomes known LOOKAHEAD minutes
before the truck reaches the gate. No language model is involved. Everything here is simulated: it compares
rules on an invented site and says nothing about savings on a real one.

Usage: python evals/month.py  ->  docs/month_eval.json
"""
from __future__ import annotations

import json
import random
import statistics as st
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sitegate.agents.city import discouraged, hold_trip  # noqa: E402
from sitegate.agents.scheduler import Infeasible  # noqa: E402
from sitegate.models import Delivery, Plan, Slot  # noqa: E402
from sitegate.scenario import solve_verified  # noqa: E402
from sitegate.site import crane_capacity, lift_radius, site  # noqa: E402

DAYS, SEED, LOOKAHEAD = 30, 2026, 30
S = site()
OPEN, CLOSE, GATE, SWAP = S["day"]["open"], S["day"]["close"], S["gate"]["pass_min"], S["changeover_min"]


def day(rng: random.Random) -> list[Delivery]:
    """10 to 16 bookings. Delays have a long tail, and concrete trucks share a delay, which is how bunching starts."""
    out, n = [], 0

    def add(kind, label, booked, service, bays, **k):
        nonlocal n
        n += 1
        late = rng.gauss(2, 6) + (rng.expovariate(1 / 20) if rng.random() < 0.25 else 0)
        out.append(Delivery(id=f"T{n}", kind=kind, label=label, booked=booked, eta=max(OPEN, round(booked + k.pop("late", late))), service=service, bays=bays, **k))

    for _ in range(rng.randint(4, 6)):
        add("dump", "Spoil removal", rng.randrange(OPEN + 5, 960, 5), 20, ["A", "B"])
    for _ in range(rng.randint(2, 3)):
        add("rebar", "Rebar", rng.randrange(OPEN + 30, 930, 5), 35, ["A", "B", "C"], crane=True, load_t=round(rng.uniform(1.5, 3.2), 1), place=(30, 20))
    for _ in range(rng.randint(1, 2)):
        add("precast", "Precast", rng.randrange(OPEN + 60, 930, 5), 40, ["A", "B", "C"], crane=True, load_t=round(rng.uniform(3.5, 6.0), 1), place=(20, 30))
    pour, shared = rng.randrange(600, 840, 5), rng.choice([0, 0, 10, 20])
    for i in range(rng.randint(3, 5)):  # a pour: the first truck is the late one, the rest keep coming
        b = pour + 25 * i
        late = rng.gauss(0, 4) + max(0, shared - 8 * i)
        add("mixer", "Concrete", b, 22, ["A", "B"], late=late, batched=round(b + late - 35))
    return out


def by_order(ds: list[Delivery], phone: bool) -> list[Slot]:
    """Serve trucks one by one in order of arrival."""
    free = {b: OPEN for b in S["bays"]}
    crane, waits, out = OPEN, [], []  # waits: (from, to) on the street
    for d in sorted(ds, key=lambda d: (d.eta, d.id)):
        best = None
        for b in d.bays:
            if d.crane and d.load_t > crane_capacity(lift_radius(b, d.place)):
                continue  # the gate manager does know which lifts are impossible
            t = max(d.eta + GATE, free[b], crane if d.crane else 0)
            if S["bays"][b]["side"] == "street":
                for a, z in S["sidewalk_rule"]["no_street_unloading"]:
                    if t < z and a < t + d.service:
                        t = z
            if best is None or t < best[0]:
                best = (t, b)
        t, b = best
        hold = False
        if phone and t - GATE > d.eta and any(a < t - GATE and d.eta < z for a, z in waits):
            hold, t = True, max(t, d.eta + GATE + hold_trip(d.eta))
        if not hold:
            waits.append((d.eta, t - GATE))
        free[b] = t + d.service + SWAP
        if d.crane:
            crane = t + d.service
        out.append(Slot(delivery=d.id, bay=b, start=t, end=t + d.service, hold=hold, flagger=b == "C"))
    return out


def twin(ds: list[Delivery]) -> tuple[list[Slot], dict]:
    """Plan on bookings, then replan every time an arrival turns out different from what was planned."""
    known = {d.id: d.model_copy(update={"eta": d.booked, "batched": None if d.batched is None else d.batched - (d.eta - d.booked)}) for d in ds}
    plan, cuts, rej = solve_verified(list(known.values()), OPEN)
    heard: set[str] = set()
    info = {"replans": 0, "rejections": rej, "ms": [], "stuck": 0}
    for now, d in sorted(((max(OPEN, d.eta - LOOKAHEAD), d) for d in ds), key=lambda x: (x[0], x[1].id)):
        heard.add(d.id)
        same = known[d.id].eta == d.eta
        known[d.id] = d
        if same:
            continue
        for k in known.values():  # a truck that has not reported is at least LOOKAHEAD minutes away
            late = now + LOOKAHEAD - k.eta
            if k.id not in heard and late > 0:
                known[k.id] = k.model_copy(update={"eta": k.eta + late, "batched": None if k.batched is None else k.batched + late})
        slots = plan.by_id()
        cur = []
        for k in known.values():
            s = slots[k.id]
            away = s.hold and k.eta < now
            real = s.start >= k.eta + GATE  # the old slot may lie before the truck's arrival, then it never happened
            fixed = real and s.start - GATE <= now or away and s.start - GATE - hold_trip(now) <= now  # unloading, or on its way in
            state = "done" if real and s.end <= now else "in_bay" if fixed else "holding" if away else "waiting" if k.eta < now else "booked"
            cur.append(k.model_copy(update={"state": state}))
        t0 = time.perf_counter()
        try:
            plan, cuts, r = solve_verified(cur, now, plan, cuts, plan.version + 1)
        except (Infeasible, RuntimeError):
            info["stuck"] += 1
            continue
        info["ms"].append((time.perf_counter() - t0) * 1000)
        info["replans"] += 1
        info["rejections"] += r
    return plan.slots, info


def measure(ds: list[Delivery], slots: list[Slot]) -> dict:
    by = {s.delivery: s for s in slots}
    street = [(d.eta, max(d.eta, by[d.id].start - GATE)) for d in ds if not by[d.id].hold]
    count = [sum(a <= t < z for a, z in street) for t in range(OPEN, CLOSE + 240)]
    lifts = sorted((by[d.id].start, by[d.id].end) for d in ds if d.crane)
    slow = discouraged()
    return {
        "street_wait_min": sum(z - a for a, z in street),
        "crosswalk_blocked_min": sum(c > S["queue"]["cap"] for c in count),
        "sidewalk_narrowed_min": sum(by[d.id].end - by[d.id].start for d in ds if by[d.id].bay == "C"),
        "crane_idle_min": lifts[-1][1] - lifts[0][0] - sum(b - a for a, b in lifts) if lifts else 0,
        "delay_min": sum(by[d.id].start - GATE - d.eta for d in ds) / len(ds),
        "held": sum(by[d.id].hold for d in ds),
        "holding_drives_min": sum(hold_trip(d.eta) for d in ds if by[d.id].hold),
        "old_concrete": sum(d.batched is not None and by[d.id].end - d.batched > S["concrete_rule"]["max_age_min"] for d in ds),
        "starts_in_slow_hour": sum(any(a <= by[d.id].start < z for a, z in slow) for d in ds),
    }


def main():
    rng, res, ms, extra, trucks = random.Random(SEED), {}, [], {"replans": 0, "rejections": 0, "stuck": 0}, 0
    for _ in range(DAYS):
        ds = day(rng)
        trucks += len(ds)
        slots, info = twin(ds)
        ms += info["ms"]
        for k in extra:
            extra[k] += info[k]
        for name, sl in (("first_come", by_order(ds, False)), ("phone_ahead", by_order(ds, True)), ("site_gate_twin", slots)):
            res.setdefault(name, []).append(measure(ds, sl))
    boot = random.Random(1)

    def ci(a, b, k):
        """95 % interval of the mean daily difference, days resampled."""
        diff = [x[k] - y[k] for x, y in zip(a, b)]
        m = sorted(st.mean(boot.choices(diff, k=len(diff))) for _ in range(4000))
        return [round(st.mean(diff), 1), round(m[100], 1), round(m[3899], 1)]

    keys = list(res["first_come"][0])
    out = {"simulated": True, "days": DAYS, "seed": SEED, "trucks": trucks, "lookahead_min": LOOKAHEAD,
           "per_day": {n: {k: round(st.mean(x[k] for x in v), 1) for k in keys} for n, v in res.items()},
           "twin_minus_phone_ahead": {k: ci(res["site_gate_twin"], res["phone_ahead"], k) for k in keys},
           "twin_minus_first_come": {k: ci(res["site_gate_twin"], res["first_come"], k) for k in keys},
           "twin": {**extra, "replan_ms_median": round(st.median(ms), 1), "replan_ms_max": round(max(ms), 1)}}
    (ROOT / "docs/month_eval.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
