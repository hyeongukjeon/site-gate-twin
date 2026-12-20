"""Run state, trace and model spending in one SQLite file. The database is the memory: a run can be picked up
from its last saved step after a crash, with no chat transcript needed."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from sitegate.site import ROOT

SCHEMA = """
create table if not exists runs(id text primary key, created real, status text, state text);
create table if not exists steps(run_id text, seq integer, data text, primary key(run_id, seq));
create table if not exists spend(at real, run_id text, usd real);
"""


class Store:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or os.environ.get("SITEGATE_DB") or ROOT / "var" / "sitegate.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=20)
        try:
            with c:
                yield c
        finally:
            c.close()

    def save(self, state: dict, step: dict | None = None) -> None:
        """State and the step that produced it are written together or not at all."""
        with self.db() as c:
            c.execute("insert into runs values(?,?,?,?) on conflict(id) do update set status=excluded.status, state=excluded.state",
                      (state["id"], state["created"], state["status"], json.dumps(state)))
            if step:
                c.execute("insert into steps values(?,?,?)", (state["id"], step["seq"], json.dumps(step)))

    def state(self, run_id: str) -> dict | None:
        with self.db() as c:
            r = c.execute("select state from runs where id=?", (run_id,)).fetchone()
        return json.loads(r[0]) if r else None

    def steps(self, run_id: str) -> list[dict]:
        with self.db() as c:
            return [json.loads(r[0]) for r in c.execute("select data from steps where run_id=? order by seq", (run_id,))]

    def unfinished(self) -> list[str]:
        with self.db() as c:
            return [r[0] for r in c.execute("select id from runs where status='running'")]

    def count_since(self, seconds: float) -> int:
        with self.db() as c:
            return c.execute("select count(*) from runs where created>?", (time.time() - seconds,)).fetchone()[0]

    def spend(self, run_id: str, usd: float) -> None:
        with self.db() as c:
            c.execute("insert into spend values(?,?,?)", (time.time(), run_id, usd))

    def spent_since(self, seconds: float) -> float:
        with self.db() as c:
            return c.execute("select coalesce(sum(usd),0) from spend where at>?", (time.time() - seconds,)).fetchone()[0]
