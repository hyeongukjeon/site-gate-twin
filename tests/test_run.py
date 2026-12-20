import json

import pytest

from sitegate.agents import coordinator as co
from sitegate.agents.coordinator import Coordinator
from sitegate.llm import LLM, Reply
from sitegate.models import Cut, Plan
from sitegate.store import Store


def test_mixers_runs_to_the_human(boss, store):
    s = boss.advance(boss.start("mixers")["id"])
    assert s["status"] == "waiting" and s["vision"]["count"] == 2 and s["still_ok"] is False
    assert [v["ok"] for v in s["verdicts"]] == [False, True]  # one real rejection, then a plan that passes
    assert s["verdicts"][0]["violations"][0]["rule"] == "crane_load"
    assert s["cuts"][0]["by"] == "verifier"
    assert s["approved"]["version"] == 1  # nothing is applied before a person says yes
    s = boss.human(s["id"], "approve")
    assert s["status"] == "approved" and s["approved"] == s["plans"][-1]


def test_quiet_case_changes_nothing(boss):
    s = boss.advance(boss.start("quiet")["id"])
    assert s["status"] == "kept" and not s["plans"]


def test_restart_continues_where_it_stopped(boss, store):
    whole = boss.advance(boss.start("mixers")["id"])
    rid = boss.start("mixers")["id"]
    for _ in range(12):  # a new process after every single step
        fresh = Store(store.path)
        s = Coordinator(fresh, LLM(fresh, enabled=False)).advance(rid, max_steps=1)
        if s["status"] != "running":
            break
    assert s["status"] == "waiting" and s["plans"] == whole["plans"] and s["cuts"] == whole["cuts"]
    seqs = [x["seq"] for x in store.steps(rid)]
    assert seqs == list(range(1, len(seqs) + 1))


def test_crash_inside_the_camera_step(boss, store, monkeypatch):
    monkeypatch.setattr(co.verifier, "check_vision", lambda ev: 1 / 0)
    rid = boss.start("quiet")["id"]
    with pytest.raises(ZeroDivisionError):
        boss.advance(rid)
    monkeypatch.undo()
    assert store.state(rid)["vision"] and store.state(rid)["vision_ok"] is None


def test_unchecked_camera_claim_cannot_lead_to_a_plan():
    s = {"plans": [], "verdicts": [], "vision": {"count": 2}, "city": 1, "sidewalk": 1, "still_ok": None}
    assert Coordinator.legal(s) == ["look_at_gate"]


def test_human_reason_becomes_a_constraint(boss):
    s = boss.advance(boss.start("mixers")["id"])
    bay = Plan(**s["plans"][-1]).by_id()["P2"].bay
    s = boss.human(s["id"], "reject", f"P2 not in bay {bay}, the stair is stacked there")
    assert s["status"] == "running" and s["cuts"][-1]["by"] == "human"
    s = boss.advance(s["id"])
    assert s["status"] == "waiting" and Plan(**s["plans"][-1]).by_id()["P2"].bay != bay


def test_unclear_reason_goes_to_a_person(boss):
    s = boss.advance(boss.start("mixers")["id"])
    s = boss.human(s["id"], "reject", "I do not like it")
    assert s["status"] == "stuck" and s["approved"]["version"] == 1


class Fake(LLM):
    """Answers with whatever the test wants the model to say."""
    def __init__(self, store, choose=None, write=None):
        super().__init__(store, enabled=False)
        self.c, self.w = choose, write

    def choose(self, *a, **k):
        return Reply(self.c, 10, 5)

    def write(self, run_id, calls, system, facts, schema):
        return Reply(self.w(facts) if self.w else None, 10, 5)


def test_model_cannot_take_an_illegal_action(store):
    boss = Coordinator(store, Fake(store, {"action": "ask_human", "why": "skip the checks"}))
    s = boss.advance(boss.start("mixers")["id"])
    assert len(s["verdicts"]) == len(s["plans"]) == 2
    assert any("not allowed" in (x.get("note") or "") for x in store.steps(s["id"]))


def test_note_with_invented_number_is_not_used(store):
    boss = Coordinator(store, Fake(store, None, lambda f: {"headline": "Saves 47 minutes", "because": "", "changes": [], "rejected": ""}))
    s = boss.advance(boss.start("mixers")["id"])
    assert "47 minutes" not in str(s["note"])
    boss = Coordinator(store, Fake(store, None, lambda f: {"headline": f"{f['changes'][0]['truck']} moves to {f['changes'][0]['start_after']}", "because": "", "changes": [], "rejected": ""}))
    s = boss.advance(boss.start("mixers")["id"])
    assert s["note"]["headline"].startswith("M")


def test_verifier_must_run_between_plan_and_human():
    base = {"plans": [{}], "verdicts": [], "vision": 1, "city": 1, "sidewalk": 1, "still_ok": False}
    assert Coordinator.legal(base) == ["verify_plan"]
    assert Coordinator.legal({**base, "verdicts": [{"ok": False}]}) == ["make_plan"]
    assert Coordinator.legal({**base, "verdicts": [{"ok": True}]}) == ["ask_human"]


def test_budget_stops_calls(store, monkeypatch):
    monkeypatch.setattr("sitegate.llm.DAILY_USD", 0.01)
    store.spend("x", 0.02)
    llm = LLM(store, enabled=False)
    llm.client = object()  # would crash if it were called
    assert llm.choose("x", 0, "", {}, []).note == "daily budget reached"


def test_number_guard():
    f = {"a": "at 13:05", "b": 11.8}
    assert co.unsupported({"t": "M1 came 13:05 at 11.8 km/h"}, f) == []
    assert co.unsupported({"t": "M1 came 13:06"}, f) == ["13:06"]
    assert co.unsupported({"t": "Saves twenty minutes"}, f) == ["twenty"]
    assert co.unsupported({"t": "Two trucks wait"}, {"seen": 2}) == []


def test_weak_camera_evidence_reaches_the_person(boss, store, frames):
    f = frames / "queue_demo.json"
    d = json.loads(f.read_text())
    d["detections"][1]["score"] = 0.4
    f.write_text(json.dumps(d))
    s = boss.advance(boss.start("mixers")["id"])
    assert s["vision"]["needs_human"] and "look at the gate" in s["note"]["because"]
    assert next(x for x in store.steps(s["id"]) if x["agent"] == "Gate Vision")["status"] == "warn"


def test_refused_camera_claim_is_not_used(boss, monkeypatch):
    """A claim that does not match its frame must not reach the plan or the note."""
    real = co.gate_vision.look
    monkeypatch.setattr(co.gate_vision, "look", lambda f: real(f).model_copy(update={"count": 5}))
    s = boss.advance(boss.start("mixers")["id"])
    assert s["vision_ok"] is False and s["vision"]["count"] is None
    assert s["status"] == "waiting"  # arrival reports alone still show that the old plan fails


def test_plain_reasons_without_a_model():
    f = co.plain_reason
    assert f("Keep the stair truck P2 out of bay B, the pump hose is there") == {"kind": "forbid_bay", "delivery": "P2", "bay": "B"}
    assert f("please leave R2 where it was") == {"kind": "lock", "delivery": "R2", "bay": ""}
    for unclear in ("keep P2 in bay B", "swap P2 and M3", "P2 not in bay A, use bay B", "", "too late"):
        assert f(unclear) is None


def test_invented_number_in_a_log_reason_is_dropped(store):
    boss = Coordinator(store, Fake(store, {"action": "look_at_gate", "why": "12 trucks are waiting"}))
    s = boss.start("mixers")
    boss.advance(s["id"], max_steps=1)
    first = store.steps(s["id"])[0]
    assert "12" not in first["summary"] and "12" in first["note"]
