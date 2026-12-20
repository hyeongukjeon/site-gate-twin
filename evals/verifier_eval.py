"""How many broken plans does the Verifier catch, and how many good ones does it refuse?

Good plans come from simulated days. Each is broken in one known way, half of them by the smallest step that
breaks the rule (one minute, 0.1 t). The expected answer comes from how the plan was broken, not from the
Verifier. This tests the checker's code. It cannot show rules that nobody wrote down.

Usage: python evals/verifier_eval.py  ->  docs/verifier_eval.json
"""
from __future__ import annotations

import json
import random

from month import GATE, OPEN, ROOT, S, SWAP, day
from sitegate.agents.city import hold_trip
from sitegate.agents.scheduler import Infeasible
from sitegate.agents.verifier import check_plan
from sitegate.models import Plan
from sitegate.scenario import solve_verified
from sitegate.site import crane_capacity, lift_radius

BREAKS = ["complete", "timing", "bay_overlap", "crane_hook", "crane_load", "sidewalk", "street_queue", "concrete_age", "work_order"]


def edit(slots, i, **k):
    return [s.model_copy(update=k) if s.delivery == i else s for s in slots]


def move(slots, i, start):
    s = next(s for s in slots if s.delivery == i)
    return edit(slots, i, start=start, end=start + s.end - s.start)


def breaks(rule, ds, slots, rng, tight):
    """One edit that must violate `rule`, or None if this day offers no chance for it."""
    by, sl = {d.id: d for d in ds}, {s.delivery: s for s in slots}
    ids = list(by)
    rng.shuffle(ids)
    if rule == "complete":
        return ds, [s for s in slots if s.delivery != ids[0]]
    if rule == "timing":
        d = by[ids[0]]
        here = d.eta + GATE + (hold_trip(d.eta) if sl[d.id].hold else 0)
        return ds, move(slots, d.id, here - (1 if tight else 15))
    if rule == "bay_overlap":
        for a in ids:
            for b in ids:
                if a != b and sl[a].bay == sl[b].bay and sl[b].start >= sl[a].end:
                    return ds, move(slots, b, sl[a].end + SWAP - 1 if tight else sl[a].start + 5)
    if rule == "crane_hook":
        c = [i for i in ids if by[i].crane]
        if len(c) > 1:
            return ds, move(slots, c[1], sl[c[0]].end - 1 if tight else sl[c[0]].start + 5)
    if rule == "crane_load":
        for i in ids:
            if by[i].crane:
                cap = crane_capacity(lift_radius(sl[i].bay, by[i].place))
                heavy = by[i].model_copy(update={"load_t": round(cap + (0.1 if tight else 3), 2)})
                return [heavy if d.id == i else d for d in ds], slots
    if rule == "sidewalk":
        for i in ids:
            if "C" in by[i].bays:
                if tight:
                    a, _ = S["sidewalk_rule"]["no_street_unloading"][1]
                    return ds, edit(slots, i, bay="C", flagger=True, start=a + 1 - by[i].service, end=a + 1)
                return ds, edit(slots, i, bay="C", flagger=False)
    if rule == "street_queue":
        o = sorted(ds, key=lambda d: d.eta)
        for a, b in zip(o, o[1:]):
            if b.eta - a.eta < 25:
                t = b.eta + GATE + (1 if tight else 12)
                return ds, edit(move(move(slots, a.id, t), b.id, t), a.id, hold=False) if not sl[b.id].hold else None
    if rule == "concrete_age":
        for i in ids:
            if by[i].batched is not None:
                old = by[i].model_copy(update={"batched": sl[i].end - S["concrete_rule"]["max_age_min"] - (1 if tight else 25)})
                return [old if d.id == i else d for d in ds], slots
    if rule == "work_order":
        o = sorted(slots, key=lambda s: s.start)
        a, b = o[0], o[-1]
        early = by[a.delivery].model_copy(update={"after": [b.delivery]})
        return [early if d.id == a.delivery else d for d in ds], slots
    return None


def main():
    rng = random.Random(99)
    res = {r: {"broken": 0, "caught": 0} for r in BREAKS}
    good = wrong = skipped = 0
    for n in range(60):
        ds = day(rng)
        try:
            plan, _, _ = solve_verified(ds, OPEN)
        except Infeasible:  # a truck so late that nothing can be planned: no good plan to start from
            skipped += 1
            continue
        good += 1
        wrong += not check_plan(plan, ds).ok
        for r in BREAKS:
            got = breaks(r, ds, plan.slots, rng, tight=n % 2 == 0)
            if not got or got[1] is None:
                continue
            v = check_plan(Plan(version=1, now=OPEN, slots=got[1]), got[0])
            res[r]["broken"] += 1
            res[r]["caught"] += r in {x.rule for x in v.violations}
    out = {"simulated": True, "good_plans": good, "good_plans_refused": wrong, "days_skipped": skipped, "broken_plans": sum(r["broken"] for r in res.values()),
           "caught": sum(r["caught"] for r in res.values()), "by_rule": res,
           "note": "Half of the broken plans miss the limit by the smallest step. Good plans come from the Scheduler, which knows most rules, so few false refusals are expected."}
    (ROOT / "docs/verifier_eval.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
