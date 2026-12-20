# Architecture and setup

## The agents

| Agent | Input | Method | Output | File |
|---|---|---|---|---|
| Gate Vision | One gate camera frame | Fine-tuned D-FINE detector and SAM 3 masks, run beforehand on a GPU | Number of trucks in the queue zone, with the frame and the detections behind it | `sitegate/agents/gate_vision.py`, `vision/` |
| City | Hour of the day | Measured speeds of one real Seoul road | Speed now, discouraged hours, driving time to the holding area | `sitegate/agents/city.py` |
| Sidewalk | Site geometry | Written rules | How many trucks may wait, width left at the street bay, closed hours | `sitegate/agents/sidewalk.py` |
| Scheduler | Deliveries, approved plan, constraints learned | OR-Tools CP-SAT | A new plan | `sitegate/agents/scheduler.py` |
| Verifier | Plan or camera claim | Plain code, separate from the Scheduler | Pass, or violations with a constraint to send back | `sitegate/agents/verifier.py` |
| Coordinator | Everything above | State machine, with a language model choosing between the legal moves | Next action, the note to the site manager | `sitegate/agents/coordinator.py` |

Only the Coordinator uses a language model. It never produces a time, a bay or a weight.

## One run

```mermaid
stateDiagram-v2
    [*] --> Observe
    Observe --> Observe: camera, road, sidewalk
    Observe --> Closed: approved plan still holds
    Observe --> Plan: approved plan is broken
    Plan --> Verify
    Verify --> Plan: rejected, with a new constraint
    Verify --> Person: passed
    Person --> Applied: approved
    Person --> Plan: sent back with a reason
    Person --> Handover: reason is unclear
    Plan --> Handover: nothing fits
```

`Coordinator.legal()` lists the moves allowed in the current state. The model sees only those as tools. If only one move is allowed, no call is made. A move outside the list is refused and the written order is used, so the model cannot skip the Verifier or the person.

## Why the Scheduler does not know the crane chart

The Scheduler knows that the crane has one hook and lifts 8 t at most. It does not know that the limit falls with the radius. The Verifier does, and returns "P2 cannot use bay C" as a constraint. This keeps the lifting check independent of the planning code, as it is on a real site, where a second person signs for a lift. It also makes the rejection in the demo a real one: nothing in the case file mentions it. The case was chosen because it triggers this check. In the 30 simulated days such a rejection is rare, see `docs/month_eval.json`.

## State and recovery

Each step writes the new state and its trace entry to SQLite in one transaction. A run needs nothing else to continue, not even the conversation with the model, because every model call is built from the saved state. At start-up the server picks up every run that was cut off. `tests/test_run.py` throws the Coordinator away after every step, builds a new one from the database and gets the same plan.

On a free host the disk is cleared when the service sleeps, so there recovery covers a crash or a restart of the process, not a new container.

## Guardrails

- Every message between agents is a Pydantic model that refuses unknown fields.
- A camera claim is counted again from the stored detections before it is used.
- The note to the site manager may contain only numbers that are in the facts. One stray number and a template is used instead.
- Notes from drivers and rejection reasons are passed to the model as data. A reason can become only one of two constraint types, for a delivery and a bay that exist.
- Limits: calls per run, dollars per day, live runs per day, runs per visitor and hour, text length, request time.
- If the model is slow, refuses, is over budget or not configured, the same machine runs on its written rules.

The limit per visitor trusts the address header set by the host's proxy and can be evaded. The daily limits cannot.

## Setup

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
python -m pytest
cp .env.example .env            # add ANTHROPIC_API_KEY, or leave it empty to run on rules
uvicorn sitegate.api:app        # http://localhost:8000
```

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Without it the Coordinator uses its written rules |
| `SITEGATE_MODEL` | `claude-opus-5-5` | Model for the Coordinator |
| `SITEGATE_DAILY_USD` | 1.0 | Model spending in 24 hours |
| `SITEGATE_DAILY_RUNS` | 60 | Live runs in 24 hours |
| `SITEGATE_ORIGINS` | none | Pages allowed to call the API from another address |
| `SITEGATE_DB` | `var/sitegate.db` | Where runs are kept |

The page in `web/` also works alone: `python -m http.server -d web` shows the recorded runs. `render.yaml` and `Dockerfile` set up the live backend, `.github/workflows/pages.yml` the page.

## Rebuilding the results

```bash
python evals/month.py            # 30 simulated days
python evals/verifier_eval.py    # plans broken on purpose
python scripts/record.py         # real runs with the model, about $0.25
```

The vision part needs an NVIDIA GPU, `requirements-vision.txt`, access to SAM 3 and the dataset archive in `data/external/mendeley/`:

```bash
cd vision
python index_mendeley.py && python prepare.py && python train.py && python evaluate.py && python build_frames.py
```
