"""The one place that talks to a language model. Budgeted, time-limited, schema-checked, and optional: when a
call is refused, fails or would break the budget, the caller gets None and falls back to its written rule."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from sitegate.site import ROOT
from sitegate.store import Store

# The project's own key and the public address win over whatever the surrounding shell or editor has set.
if load_dotenv(ROOT / ".env", override=True) and os.environ.get("ANTHROPIC_API_KEY"):
    os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)
API = "https://api.anthropic.com"
MODEL = os.environ.get("SITEGATE_MODEL", "claude-opus-5-5")
PRICE = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.1, 0.5)}  # USD per million tokens
DAILY_USD = float(os.environ.get("SITEGATE_DAILY_USD", "1.0"))
RUN_CALLS = int(os.environ.get("SITEGATE_RUN_CALLS", "16"))


@dataclass
class Reply:
    value: dict | None
    tokens_in: int = 0
    tokens_out: int = 0
    note: str = ""
    calls: int = 1


class LLM:
    def __init__(self, store: Store, enabled: bool = True):
        self.store = store
        self.client = anthropic.Anthropic(base_url=API, timeout=45.0, max_retries=2) if enabled and os.environ.get("ANTHROPIC_API_KEY") else None

    def _ask(self, run_id: str, calls: int, **kw) -> tuple[object | None, Reply]:
        if self.client is None:
            return None, Reply(None, note="no model configured")
        if calls >= RUN_CALLS:
            return None, Reply(None, note="run call limit reached")
        if self.store.spent_since(86400) >= DAILY_USD:
            return None, Reply(None, note="daily budget reached")
        try:
            r = self.client.beta.messages.create(
                model=MODEL, max_tokens=4000, betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)
        except anthropic.RateLimitError:
            return None, Reply(None, note="rate limited")
        except anthropic.APIStatusError as e:
            return None, Reply(None, note=f"API error {e.status_code}")
        except anthropic.APIConnectionError:
            return None, Reply(None, note="no connection or timeout")
        i, o = r.usage.input_tokens, r.usage.output_tokens
        a, b = PRICE.get(MODEL, (10.0, 50.0))
        self.store.spend(run_id, (i * a + o * b) / 1e6)
        if r.stop_reason not in ("end_turn", "tool_use"):
            return None, Reply(None, i, o, f"stopped: {r.stop_reason}")
        return r, Reply(None, i, o)

    def choose(self, run_id: str, calls: int, system: str, facts: dict, tools: list[dict]) -> Reply:
        """Ask for exactly one tool call."""
        r, rep = self._ask(run_id, calls, system=system, output_config={"effort": "low"},
                           tools=[{**t, "strict": True} for t in tools],
                           tool_choice={"type": "auto", "disable_parallel_tool_use": True},
                           messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}])
        if r is None:
            return rep
        use = next((b for b in r.content if b.type == "tool_use"), None)
        if use is None:
            rep.note = "model answered without choosing an action"
        else:
            rep.value = {"action": use.name, **use.input}
        return rep

    def write(self, run_id: str, calls: int, system: str, facts: dict, schema: type[BaseModel]) -> Reply:
        """Ask for a JSON object that fits the schema. One retry, then give up."""
        js = {**schema.model_json_schema(), "additionalProperties": False}
        total = Reply(None)
        for n in range(2):
            total.calls = n + 1
            r, rep = self._ask(run_id, calls + n, system=system,
                               output_config={"effort": "low", "format": {"type": "json_schema", "schema": js}},
                               messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}])
            total.tokens_in += rep.tokens_in
            total.tokens_out += rep.tokens_out
            total.note = rep.note
            if r is None:
                return total
            try:
                total.value = schema.model_validate_json(next(b.text for b in r.content if b.type == "text")).model_dump()
                return total
            except (ValidationError, StopIteration):
                total.note = "reply did not fit the schema"
        return total
