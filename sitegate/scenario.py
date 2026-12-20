from __future__ import annotations

import json
import re

from sitegate.agents.scheduler import solve
from sitegate.agents.verifier import check_plan
from sitegate.models import Cut, Delivery, Plan
from sitegate.site import SIM, site


def load(scenario_id: str) -> dict:
    if not re.fullmatch(r"[a-z0-9_]{1,40}", scenario_id) or not (SIM / f"scenario_{scenario_id}.json").exists():
        raise KeyError(scenario_id)
    return json.loads((SIM / f"scenario_{scenario_id}.json").read_text(encoding="utf-8"))


def solve_verified(deliveries: list[Delivery], now: int, current: Plan | None = None, cuts: list[Cut] = (), version: int = 1,
                   tries: int = 6, **kw) -> tuple[Plan, list[Cut], int]:
    """Scheduler and Verifier in a loop without any language model. Returns plan, cuts learned, rejections."""
    cuts = list(cuts)
    for n in range(tries):
        plan = solve(deliveries, now, version + n, current, cuts, **kw)
        verdict = check_plan(plan, deliveries)
        if verdict.ok:
            return plan, cuts, n
        new = [v.cut for v in verdict.violations if v.cut and v.cut.id not in {c.id for c in cuts}]
        if not new:
            raise RuntimeError("Verifier rejected the plan without a usable cut: " + "; ".join(v.detail for v in verdict.violations))
        cuts += new
    raise RuntimeError("No verified plan after several tries")


def morning(sc: dict) -> tuple[list[Delivery], Plan]:
    """The plan approved the day before: everything on time."""
    ds = [Delivery(**d) for d in sc["deliveries"]]
    plan, _, _ = solve_verified(ds, site()["day"]["open"])
    return ds, plan


def situation(sc: dict) -> tuple[list[Delivery], Plan]:
    """Deliveries as known at `now`: the morning plan has run until then, plus the arrivals in `updates`."""
    ds, plan = morning(sc)
    up = {u["id"]: u for u in sc["updates"]}
    old, now, out = plan.by_id(), sc["now"], []
    for d in ds:
        u = up.get(d.id)
        if u:
            d = d.model_copy(update={k: u[k] for k in ("eta", "batched", "state") if k in u})
        elif old[d.id].end <= now:
            d = d.model_copy(update={"state": "done"})
        elif old[d.id].start <= now:
            d = d.model_copy(update={"state": "in_bay"})
        out.append(d)
    return out, plan
