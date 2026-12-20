"""Scheduler agent: assigns every delivery to a bay and a start time with OR-Tools CP-SAT.

It knows the crane's single hook and its nominal limit, but not the load chart by radius. Lifting
checks are done by the Verifier, a separate check, as on a real site. When the Verifier rejects a lift it
sends back a cut ("P1 cannot use bay C") and the model is solved again with it.
"""
from __future__ import annotations

from ortools.sat.python import cp_model

from sitegate.agents.city import discouraged, hold_trip
from sitegate.agents.sidewalk import report as sidewalk_report
from sitegate.models import Cut, CutKind, Delivery, Plan, Slot, hhmm
from sitegate.site import site

GRACE = 5  # minutes to clear the street, granted only when more trucks stand there than may wait
WEIGHTS = {"street_wait": 6, "delay": 2, "hold": 12, "slow_hour": 10, "move_bay": 8, "move_start": 1, "street_bay": 12}


class Infeasible(RuntimeError):
    pass


def solve(deliveries: list[Delivery], now: int, version: int = 1, current: Plan | None = None,
          cuts: list[Cut] = (), time_limit: float = 5.0, seed: int = 7) -> Plan:
    s = site()
    open_, close = s["day"]["open"], s["day"]["close"]
    gate, change = s["gate"]["pass_min"], s["changeover_min"]
    walk, slow = sidewalk_report(), discouraged()
    old = current.by_id() if current else {}
    grace = GRACE if sum(d.state == "waiting" for d in deliveries) > walk.queue_cap else 0
    m = cp_model.CpModel()
    start, end, hold, use = {}, {}, {}, {}
    bay_iv: dict[str, list] = {b: [] for b in s["bays"]}
    crane_iv, street_iv, cost = [], [], []
    frozen = {d.id for d in deliveries if d.state in ("in_bay", "done")}

    for d in deliveries:
        if d.id in frozen:
            o = old[d.id]
            start[d.id] = m.new_constant(o.start)
            end[d.id] = m.new_constant(o.end)
            hold[d.id] = m.new_constant(int(o.hold))
            use[d.id] = {b: m.new_constant(int(b == o.bay)) for b in s["bays"]}
            bay_iv[o.bay].append(m.new_fixed_size_interval_var(o.start, d.service + change, f"fz{d.id}"))
            if d.crane:
                crane_iv.append(m.new_fixed_size_interval_var(o.start, d.service, f"fc{d.id}"))
            continue
        waiting = d.state == "waiting"
        ready = max((now if waiting else max(d.eta, now)) + gate, open_)
        if ready + d.service > close:
            raise Infeasible(f"{d.id} arrives too late to be unloaded before {hhmm(close)}")
        st = m.new_int_var(ready, close - d.service, f"s{d.id}")
        en = m.new_int_var(ready + d.service, close, f"e{d.id}")
        m.add(en == st + d.service)
        h = m.new_bool_var(f"h{d.id}")
        start[d.id], end[d.id], hold[d.id] = st, en, h
        use[d.id] = {}
        for b in s["bays"]:
            u = m.new_bool_var(f"u{d.id}{b}")
            use[d.id][b] = u
            ok = b in d.bays and (not d.crane or d.load_t <= s["crane"]["max_t"])
            if s["bays"][b]["side"] == "street" and not walk.street_bay_allowed:
                ok = False
            if not ok:
                m.add(u == 0)
                continue
            bay_iv[b].append(m.new_optional_interval_var(st, d.service + change, st + d.service + change, u, f"b{d.id}{b}"))
            if s["bays"][b]["side"] == "street":
                cost.append(WEIGHTS["street_bay"] * u)
                for k, (a, z) in enumerate(walk.closed_windows):
                    before = m.new_bool_var(f"w{d.id}{k}")
                    m.add(en <= a).only_enforce_if(u, before)
                    m.add(st >= z).only_enforce_if(u, before.negated())
        m.add_exactly_one(use[d.id].values())
        if d.crane:
            crane_iv.append(m.new_interval_var(st, d.service, en, f"c{d.id}"))
        if d.batched is not None:
            m.add(en <= d.batched + s["concrete_rule"]["max_age_min"])

        # A truck waits on the street from q0 until it drives in, or it goes to the holding area and
        # comes back just in time, with no street time at all.
        q0 = now + grace if waiting else max(d.eta, now)
        trip = hold_trip(min(max(q0, open_), close - 1))
        m.add(st >= q0 + gate + (2 * trip if waiting else trip)).only_enforce_if(h)
        if d.state == "holding":
            m.add(h == 1)
        wait = m.new_int_var(0, close, f"q{d.id}")
        m.add(wait >= st - gate - q0).only_enforce_if(h.negated())
        street_iv.append(m.new_optional_interval_var(q0, wait, q0 + wait, h.negated(), f"r{d.id}"))
        cost += [WEIGHTS["street_wait"] * wait, WEIGHTS["hold"] * h, WEIGHTS["delay"] * (st - ready)]
        # starting in an hour when the road is at its slowest
        for k, (a, z) in enumerate(slow):
            if z <= ready:
                continue
            inside, lo, hi = (m.new_bool_var(f"{n}{d.id}{k}") for n in ("i", "l", "g"))
            m.add(st < a).only_enforce_if(lo)
            m.add(st >= z).only_enforce_if(hi)
            m.add_bool_or(inside, lo, hi)
            cost.append(WEIGHTS["slow_hour"] * inside)
        if d.id in old:
            cost.append(WEIGHTS["move_bay"] * (1 - use[d.id][old[d.id].bay]))
            dev = m.new_int_var(0, close, f"d{d.id}")
            m.add_abs_equality(dev, st - old[d.id].start)
            cost.append(WEIGHTS["move_start"] * dev)

    for b in bay_iv:
        m.add_no_overlap(bay_iv[b])
    m.add_no_overlap(crane_iv)
    m.add_cumulative(street_iv, [1] * len(street_iv), walk.queue_cap)
    for d in deliveries:
        for p in d.after:
            if p in end and d.id not in frozen:
                m.add(start[d.id] >= end[p])
    for c in cuts:
        if c.delivery in frozen or c.delivery not in use:
            continue
        if c.kind == CutKind.forbid_bay:
            m.add(use[c.delivery][c.bay] == 0)
        elif c.kind == CutKind.lock:
            m.add(use[c.delivery][c.bay] == 1)
            m.add(start[c.delivery] == c.start)

    # bays A and B are often equally good; a tiny preference keeps the answer unique
    ties = sum(i * use[d.id][b] for d in deliveries if d.id not in frozen for i, b in enumerate(s["bays"]))
    m.minimize(100 * sum(cost) + ties)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.random_seed = seed
    solver.parameters.num_workers = 1  # one worker makes the same input give the same plan every time
    status = solver.solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise Infeasible(f"No plan satisfies the constraints ({solver.status_name(status)})")
    slots = []
    for d in deliveries:
        bay = next(b for b, u in use[d.id].items() if solver.value(u))
        st = solver.value(start[d.id])
        slots.append(Slot(delivery=d.id, bay=bay, start=st, end=st + d.service, hold=bool(solver.value(hold[d.id])),
                          flagger=s["bays"][bay]["side"] == "street" and walk.flagger_needed))
    slots.sort(key=lambda x: (x.start, x.delivery))
    return Plan(version=version, now=now, slots=slots, solver=solver.status_name(status), objective=solver.objective_value / 100)


def diff(old: Plan | None, new: Plan) -> list[dict]:
    """What changed for the people on site, in plan order."""
    if not old:
        return []
    o = old.by_id()
    out = []
    for s in new.slots:
        p = o.get(s.delivery)
        if p and (p.bay, p.start, p.hold) != (s.bay, s.start, s.hold):
            out.append({"delivery": s.delivery, "bay": [p.bay, s.bay], "start": [p.start, s.start], "hold": [p.hold, s.hold]})
    return out
