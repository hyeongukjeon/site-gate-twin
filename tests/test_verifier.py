"""One broken plan per rule, plus the value right at the limit, which must pass."""
import pytest

from sitegate import scenario
from sitegate.agents.verifier import check_plan, check_vision
from sitegate.models import Delivery, Plan, Slot, VisionEvent
from sitegate.site import crane_capacity, lift_radius


def d(id="X1", **k):
    return Delivery(**{"id": id, "kind": "dump", "label": "t", "booked": 600, "eta": 600, "service": 20, "bays": ["A", "B", "C"], **k})


def s(id="X1", bay="A", start=602, n=20, **k):
    return Slot(delivery=id, bay=bay, start=start, end=start + n, flagger=bay == "C", **k)


def rules(ds, slots, now=420):
    return {v.rule for v in check_plan(Plan(version=1, now=now, slots=slots), ds).violations}


def test_good_plan_passes():
    sc = scenario.load("mixers")
    ds, plan = scenario.morning(sc)
    v = check_plan(plan, ds)
    assert v.ok and {c.rule for c in v.checks} >= {"complete", "timing", "bay_overlap", "crane_hook", "crane_load", "street_queue", "work_order", "concrete_age"}


def test_missing_and_duplicate():
    assert rules([d(), d("X2")], [s()]) == {"complete"}
    assert "complete" in rules([d()], [s(), s(bay="B")])


def test_bay_changeover():
    two = [d(), d("X2", eta=560)]
    assert rules(two, [s(), s("X2", start=625, hold=True)]) == {"bay_overlap"}  # 3 min to swap, 4 needed
    assert rules(two, [s(), s("X2", start=626, hold=True)]) == set()


def test_too_early_and_holding_trip():
    assert rules([d()], [s(start=601)]) == {"timing"}
    assert rules([d()], [s(start=603, hold=True)]) == {"timing"}  # cannot be back from the holding area yet


def test_finished_truck_must_have_arrived():
    assert rules([d(state="done", eta=700)], [s()], now=720) == {"timing"}
    assert rules([d(state="done")], [s()], now=720) == set()


def test_crane_hook():
    a, b = d(crane=True, load_t=1, place=(30, 20)), d("X2", crane=True, load_t=1, place=(30, 20))
    assert rules([a, b], [s(), s("X2", bay="B")]) == {"crane_hook"}


@pytest.mark.parametrize("extra,bad", [(0.0, False), (0.05, True)])
def test_crane_load_at_the_limit(extra, bad):
    place = (20.0, 30.0)
    cap = crane_capacity(lift_radius("C", place))
    x = d(crane=True, load_t=cap + extra, place=place)
    v = check_plan(Plan(version=1, now=420, slots=[s(bay="C")]), [x])
    assert ("crane_load" in {i.rule for i in v.violations}) is bad
    if bad:
        assert v.violations[0].cut.bay == "C" and v.violations[0].cut.by == "verifier"


def test_sidewalk_windows_and_flagger():
    x = d(eta=500, booked=500)
    assert rules([x], [s(bay="C", start=521)]) == {"sidewalk"}  # 08:41, people walk to school until 09:00
    assert rules([x], [s(bay="C", start=540)]) == set()
    assert rules([d()], [Slot(delivery="X1", bay="C", start=602, end=622, flagger=False)]) == {"sidewalk"}


def test_street_queue_cap():
    ds = [d(), d("X2", eta=601)]
    assert rules(ds, [s(start=610), s("X2", bay="B", start=610)]) == {"street_queue"}
    assert rules(ds, [s(), s("X2", bay="B", start=610)]) == set()


def test_grace_only_when_the_street_is_over_the_limit():
    one = [d(state="waiting", eta=595), d("X2", eta=601)]
    late = [s(start=606), s("X2", bay="B", start=606)]
    assert rules(one, late, now=600) == {"street_queue"}  # one truck is allowed, so there is nothing to clear
    two = [d(state="waiting", eta=595), d("X2", state="waiting", eta=596)]
    assert rules(two, late, now=600) == set()


def test_work_order():
    ds = [d(), d("X2", after=["X1"])]
    assert "work_order" in rules(ds, [s(), s("X2", bay="B")])


def test_concrete_age_at_the_limit():
    assert rules([d(batched=532)], [s()]) == set()  # exactly 90 min
    assert rules([d(batched=531)], [s()]) == {"concrete_age"}


def claim(**k):
    return VisionEvent(**{"type": "street_queue", "count": 2, "confidence": 0.8, "frame_id": "queue_demo", "camera": "test", "detections": [0, 1], **k})


def test_camera_claims_need_evidence():
    assert check_vision(claim()).ok
    assert not check_vision(claim(count=3, detections=[0, 1, 2])).ok  # counts a car
    assert not check_vision(claim(frame_id="no_such_frame")).ok
    assert not check_vision(claim(frame_id="../../etc/passwd")).ok
    assert not check_vision(claim(confidence=0.3)).ok
    assert check_vision(claim(confidence=0.3, needs_human=True)).ok
