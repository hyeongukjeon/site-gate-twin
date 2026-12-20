import json

import pytest
from PIL import Image

from sitegate import evidence
from sitegate.agents.coordinator import Coordinator
from sitegate.llm import LLM
from sitegate.store import Store

ZONE = [[100, 100], [900, 100], [900, 500], [100, 500]]


@pytest.fixture(autouse=True)
def frames(tmp_path, monkeypatch):
    """Two small stand-in frames, so the tests do not depend on the real footage."""
    d = tmp_path / "frames"
    d.mkdir()
    trucks = [{"cls": "truck", "score": 0.9, "box": [200, 200, 300, 400]}, {"cls": "truck", "score": 0.8, "box": [500, 200, 600, 400]},
              {"cls": "car", "score": 0.9, "box": [400, 300, 450, 400]}, {"cls": "truck", "score": 0.9, "box": [920, 200, 990, 400]}]
    for name, det in (("queue_demo", trucks), ("quiet_demo", trucks[2:])):
        Image.new("RGB", (8, 8)).save(d / f"{name}.jpg")
        (d / f"{name}.json").write_text(json.dumps({"camera": "test", "queue_zone": ZONE, "threshold": 0.35, "detections": det}))
    monkeypatch.setattr(evidence, "FRAMES", d)
    return d


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "t.db")


@pytest.fixture
def boss(store):
    return Coordinator(store, LLM(store, enabled=False))
