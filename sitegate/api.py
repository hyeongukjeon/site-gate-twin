"""HTTP API and static files. Public visitors may start live runs, so every costly path has a limit."""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from sitegate import evidence, llm, scenario
from sitegate.agents.coordinator import Coordinator
from sitegate.site import ROOT, SIM, road_profile, site
from sitegate.store import Store

DAILY_RUNS = int(os.environ.get("SITEGATE_DAILY_RUNS", "60"))
PER_VISITOR = 6  # runs per hour
ORIGINS = [o for o in os.environ.get("SITEGATE_ORIGINS", "").split(",") if o]

store = Store()
boss = Coordinator(store)
locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
recent: dict[str, deque] = defaultdict(deque)


def drive(run_id: str) -> None:
    with locks[run_id]:
        try:
            boss.advance(run_id)
        except Exception:  # the run must not hang in "running" for the visitor
            s = store.state(run_id)
            s["status"] = "failed"
            store.save(s)
            raise


@asynccontextmanager
async def lifespan(_: FastAPI):
    for rid in store.unfinished():  # runs cut off by a restart go on from their last saved step
        threading.Thread(target=drive, args=(rid,), daemon=True).start()
    yield


app = FastAPI(title="Site Gate Twin", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"], allow_headers=["content-type"])


class Start(BaseModel):
    scenario: str = Field(max_length=40)


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field("", max_length=300)


def limit(request: Request) -> None:
    who = request.client.host if request.client else "?"
    q, now = recent[who], time.time()
    while q and q[0] < now - 3600:
        q.popleft()
    for k in [k for k, v in recent.items() if v is not q and (not v or v[-1] < now - 3600)]:
        del recent[k]
    if len(q) >= PER_VISITOR:
        raise HTTPException(429, "You have started several runs this hour. The recorded run stays available.")
    if store.count_since(86400) >= DAILY_RUNS:
        raise HTTPException(429, "Today's live runs are used up. The recorded run stays available.")
    q.append(now)


def view(s: dict) -> dict:
    return {**s, "steps": store.steps(s["id"])}


@app.get("/api/health")
def health():
    return {"ok": True, "model": llm.MODEL if boss.llm.client else None, "budget_left": store.spent_since(86400) < llm.DAILY_USD}


@app.get("/api/world")
def world():
    return {"site": site(), "road": road_profile(), "scenarios": [
        {k: sc[k] for k in ("id", "title", "summary", "now", "camera_frame")} for sc in (scenario.load(p.stem.removeprefix("scenario_")) for p in sorted(SIM.glob("scenario_*.json")))]}


@app.get("/api/frames/{frame_id}")
def frame(frame_id: str):
    f = evidence.load(frame_id)
    if f is None:
        raise HTTPException(404, "No such frame")
    return f


@app.get("/api/frames/{frame_id}/image")
def frame_image(frame_id: str):
    if evidence.load(frame_id) is None:
        raise HTTPException(404, "No such frame")
    return FileResponse(evidence.FRAMES / f"{frame_id}.jpg")


@app.post("/api/runs", status_code=201)
def start(body: Start, request: Request):
    try:
        scenario.load(body.scenario)
    except KeyError:
        raise HTTPException(404, "No such scenario") from None
    limit(request)
    s = boss.start(body.scenario)
    threading.Thread(target=drive, args=(s["id"],), daemon=True).start()
    return view(s)


@app.get("/api/runs/{run_id}")
def run(run_id: str):
    s = store.state(run_id)
    if s is None:
        raise HTTPException(404, "No such run")
    return view(s)


@app.post("/api/runs/{run_id}/decision")
def decide(run_id: str, body: Decision):
    if store.state(run_id) is None:
        raise HTTPException(404, "No such run")
    with locks[run_id]:
        try:
            s = boss.human(run_id, body.decision, body.reason)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
    if s["status"] == "running":
        threading.Thread(target=drive, args=(run_id,), daemon=True).start()
    return view(s)


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
