"""Run every scenario for real, with the language model, and save what happened for the page that needs no server.

Nothing in the recording is edited. Writes traces/<scenario>.json, docs/latency.json and web/replay/.
Usage: python scripts/record.py [--runs 5]   (a run costs about $0.03)
"""
from __future__ import annotations

import argparse
import json
import shutil
import statistics as st
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sitegate import evidence, scenario  # noqa: E402
from sitegate.agents.coordinator import Coordinator  # noqa: E402
from sitegate.site import SIM, road_profile, site  # noqa: E402
from sitegate.store import Store  # noqa: E402

REASON = {"mixers": "The stair P2 would stand too close to the concrete pump in bay B. Use another bay."}
BASE = ("scenario", "title", "now", "deliveries", "approved", "updates", "camera_frame")


def end(s: dict) -> dict:
    return {k: s[k] for k in ("status", "note", "ready_after_s")}


def read(name: str):
    p = ROOT / "docs" / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def record(boss: Coordinator, store: Store, sid: str) -> dict:
    s = boss.start(sid)
    base = {k: s[k] for k in BASE}
    s = boss.advance(s["id"])
    rec = {"base": base, "steps": store.steps(s["id"]), "end": end(s)}
    if s["status"] == "waiting":
        other = store.state(s["id"]) | {"id": s["id"] + "b"}  # the same case, sent back instead of approved
        for x in rec["steps"]:
            store.save(other, x)
        boss.human(s["id"], "approve")
        rec["approve"] = store.steps(s["id"])[-1]
        n = len(rec["steps"])
        boss.human(other["id"], "reject", REASON[sid])
        t = boss.advance(other["id"])
        rec["sent_back"] = {"reason": REASON[sid], "steps": store.steps(t["id"])[n:], "end": end(t)}
        if t["status"] == "waiting":
            boss.human(t["id"], "approve")
            rec["sent_back"]["approve"] = store.steps(t["id"])[-1]
    print(sid, s["status"], s["ready_after_s"], "s", flush=True)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5, help="full runs for the latency figure")
    a = ap.parse_args()
    out = ROOT / "web/replay"
    (out / "frames").mkdir(parents=True, exist_ok=True)
    (ROOT / "traces").mkdir(exist_ok=True)
    store = Store(Path(tempfile.mkdtemp()) / "record.db")
    boss, runs, frames, scs = Coordinator(store), {}, {}, []
    for p in sorted(SIM.glob("scenario_*.json")):
        sc = scenario.load(p.stem.removeprefix("scenario_"))
        scs.append({k: sc[k] for k in ("id", "title", "summary", "now", "camera_frame")})
        runs[sc["id"]] = record(boss, store, sc["id"])
        (ROOT / "traces" / f"{sc['id']}.json").write_text(json.dumps(runs[sc["id"]], indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
        name = sc["camera_frame"]
        shutil.copy(evidence.FRAMES / f"{name}.jpg", out / "frames")
        frames[name] = {**evidence.load(name), "src": f"replay/frames/{name}.jpg"}

    if a.runs:
        before = store.spent_since(9e9)
        t = [boss.advance(boss.start("mixers")["id"])["ready_after_s"] for _ in range(a.runs)]
        usd = (store.spent_since(9e9) - before) / a.runs
        rule = [boss.advance(boss.start("mixers", use_model=False)["id"])["ready_after_s"] for _ in range(20)]
        (ROOT / "docs/latency.json").write_text(json.dumps({
            "from": "case opened", "to": "plan waiting for approval", "runs": a.runs, "median_s": round(st.median(t), 1), "max_s": round(max(t), 1), "all_s": t,
            "usd_per_run": round(usd, 3), "rule_runs": 20, "rule_median_s": round(st.median(rule), 2)}, indent=1), encoding="utf-8", newline="\n")
        print("latency", t, "without model", st.median(rule))
    (out / "data.json").write_text(json.dumps({
        "world": {"site": site(), "road": road_profile(), "scenarios": scs}, "frames": frames, "runs": runs,
        "measured": {"vision": read("vision_eval.json"), "month": read("month_eval.json"), "verifier": read("verifier_eval.json"), "latency": read("latency.json")}},
        ensure_ascii=False), encoding="utf-8", newline="\n")
    print("spent $", round(store.spent_since(9e9), 3))


if __name__ == "__main__":
    main()
