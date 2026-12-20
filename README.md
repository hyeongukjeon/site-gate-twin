# Site Gate Twin

Agents that reschedule truck deliveries to a city construction site before the trucks block the street.

**Simulated site.** The site, the bookings and the crane are invented. The road speeds are measured. The camera frames are real, but they come from a public dataset of one earthworks site and stand in for a gate camera. No company or site data was used.

## The problem

Trucks with concrete, steel, precast parts and spoil share one gate, a few unloading bays and one crane. When they bunch up, they queue on a public road, and the second truck in the queue stands on the crosswalk. The delivery plan is a table made the day before. When it breaks, someone at the gate looks, phones and improvises.

## What it does

1. **Gate Vision** counts the trucks in the queue zone of a camera frame and keeps the frame as evidence.
2. **City** knows how slow the road outside is at this hour, from measured speeds on Eulji-ro in Seoul.
3. **Sidewalk** says how many trucks may wait and how much of the sidewalk has to stay free. The 2 m minimum is from the Korean road structure rules, Article 16(3).
4. **Scheduler** makes a new plan with an exact solver (OR-Tools CP-SAT).
5. **Verifier** checks the plan against nine written rules and sends it back with a reason when one is broken.
6. **Coordinator** decides who works next and writes the note for the site manager.
7. **A person approves.** Nothing changes before that. A plan can also be sent back in plain words, and the reason becomes a constraint.

The demo case: three concrete mixers reach the gate within ten minutes, in the slowest hour on the street. The Scheduler moves a precast stair to the street bay. The Verifier refuses, because the crane cannot lift 5.2 t that far out. The second plan sends one mixer and the stair to a holding area.

Two design choices matter most. The language model chooses between steps but never writes a time, a bay or a weight, and code checks every number in its note. And the Verifier shares no code with the Scheduler, so it does not repeat its mistakes.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
python -m pytest
uvicorn sitegate.api:app        # http://localhost:8000
```

It runs without an API key, on written rules. With `ANTHROPIC_API_KEY` in `.env` the Coordinator uses Claude. The page in `web/` also works without any server and shows recorded runs. Agents, states, limits and deployment are described in [docs/architecture.md](docs/architecture.md).

<!-- results -->

## Limits

- No real site has used this. There is no data from a real gate, crane or delivery plan.
- The frames show dump trucks on a hillside site. The detector cannot tell a mixer from a dump truck, so the kind of truck comes from the booking.
- Training and test images come from different days but from the same cameras. Results at another site will be lower until they are measured there.
- The holding area, the crane chart, the school hours and the unloading times are assumptions, marked in `data/sim/site.json`.
- The live demo replays stored detections. It does not run the detector on a new image.

## Data, licences, earlier work

Everything used is listed in [THIRD_PARTY.md](THIRD_PARTY.md). The SAM 3 wrapper and the blur function come from my earlier project [DumpSpot](https://github.com/hyeongukjeon/dumpspot) (MIT). The rest is new.

The code was written with Claude Code, starting on December 21, 2026, within the hackathon's build window of December 1 to 31.

MIT licence.
