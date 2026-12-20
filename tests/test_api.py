import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch, store, boss):
    monkeypatch.setenv("SITEGATE_DB", str(tmp_path / "api.db"))
    from sitegate import api
    monkeypatch.setattr(api, "store", store)
    monkeypatch.setattr(api, "boss", boss)
    api.recent.clear()
    with TestClient(api.app) as c:
        yield c


def wait(c, rid):
    for _ in range(100):
        r = c.get(f"/api/runs/{rid}").json()
        if r["status"] != "running":
            return r
        time.sleep(0.05)
    raise AssertionError("still running")


def test_whole_run_over_http(client):
    r = client.post("/api/runs", json={"scenario": "mixers"})
    assert r.status_code == 201
    r = wait(client, r.json()["id"])
    assert r["status"] == "waiting" and r["steps"]
    assert client.post(f"/api/runs/{r['id']}/decision", json={"decision": "approve"}).json()["status"] == "approved"
    assert client.post(f"/api/runs/{r['id']}/decision", json={"decision": "approve"}).status_code == 409


def test_bad_input(client):
    assert client.post("/api/runs", json={"scenario": "../site"}).status_code == 404
    assert client.get("/api/runs/nope").status_code == 404
    assert client.get("/api/frames/..%2F..%2F.env").status_code == 404
    rid = client.post("/api/runs", json={"scenario": "quiet"}).json()["id"]
    assert client.post(f"/api/runs/{rid}/decision", json={"decision": "approve", "reason": "x" * 400}).status_code == 422


def test_visitor_limit(client):
    codes = [client.post("/api/runs", json={"scenario": "quiet"}).status_code for _ in range(7)]
    assert codes[:6] == [201] * 6 and codes[6] == 429


def test_unfinished_run_resumes_at_startup(store, boss, tmp_path, monkeypatch):
    monkeypatch.setenv("SITEGATE_DB", str(tmp_path / "api.db"))
    from sitegate import api
    monkeypatch.setattr(api, "store", store)
    monkeypatch.setattr(api, "boss", boss)
    rid = boss.start("mixers")["id"]
    boss.advance(rid, max_steps=3)
    with TestClient(api.app) as c:
        assert wait(c, rid)["status"] == "waiting"
