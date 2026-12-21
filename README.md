# Site Gate Twin

Agents that reschedule truck deliveries to a city construction site before the trucks block the street.

**Try it:** https://hyeongukjeon.github.io/site-gate-twin/. The recorded run plays at once. "Run it live" calls the backend on Render's free plan, which sleeps when idle, so the first live run can take about a minute to start.

**Simulated site.** The site, the bookings and the crane are invented. The road speeds are measured. The camera frames are real, but they come from a public dataset of one earthworks site and stand in for a gate camera. No company or site data was used.

## The problem

Trucks with concrete, steel, precast parts and spoil share one gate, a few unloading bays and one crane. When they bunch up, they queue on a public road, and the second truck in the queue stands on the crosswalk. The delivery plan is a table made the day before. When it breaks, someone at the gate looks, phones and improvises.

## What it does

1. **Gate Vision** counts the trucks in the queue zone of a camera frame and keeps the frame as evidence.
2. **City** knows how slow the road outside is at this hour, from measured speeds on Eulji-ro in Seoul.
3. **Sidewalk** says how many trucks may wait and how much of the sidewalk has to stay free. The 2 m minimum is from the Korean road structure rules, Article 16(3).
4. **Scheduler** makes a new plan with an exact solver (OR-Tools CP-SAT).
5. **Verifier** checks the plan against ten written rules and sends it back with a reason when one is broken.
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

## Results

**Seeing trucks, real images.** 1000 images from 103 clips, recorded on two days the detector was not trained on. Same site and cameras as in training. Brackets: 95 % interval, resampled by clip.

| Class | Objects | Precision | Recall | Precision, not fine-tuned | Recall, not fine-tuned |
|---|---:|---:|---:|---:|---:|
| truck | 2532 | 86.5 % (83 to 89) | 55.8 % (48 to 63) | 62.9 % | 31.7 % |
| car | 4176 | 70.8 % (64 to 77) | 72.8 % (68 to 78) | 60.1 % | 39.0 % |
| heavy machine | 4177 | 96.9 % (96 to 98) | 84.2 % (80 to 87) | no such class | no such class |

The agents use the truck count in the queue zone. It was exactly right in 67.6 % of 615 frames. Of 143 frames with two or more trucks, 89 were found, with 5 false alarms. Without fine-tuning the count was right in 66.5 %, with 79 found and 12 false alarms. So fine-tuning helped much with boxes and only a little with the count.

**Rescheduling, simulated.** 30 invented days, 396 trucks, the same trucks and delays for all three. "Phoning" means the gate sends the next truck to the holding area when one is already waiting. These numbers compare rules on an invented site. They are not savings on a real one.

| Average per day | First come, first served | Phoning | Site Gate Twin | Difference to phoning (95 %) |
|---|---:|---:|---:|---:|
| Waiting on the street, min | 48.8 | 34.4 | 1.2 | -33.2 (-42.2 to -24.8) |
| Crosswalk blocked, min | 7.7 | 0 | 0 | +0 (0 to 0) |
| Sidewalk narrowed at bay C, min | 9.3 | 9.3 | 19 | +9.7 (2.7 to 17.7) |
| Trucks sent to the holding area | 0 | 0.6 | 2.4 | +1.8 (1.4 to 2.2) |
| Extra driving to the holding area, min | 0 | 4.2 | 16.1 | +11.9 (9.0 to 15) |
| Mean delay per truck, min | 3.8 | 3.8 | 3.9 | +0.1 (-0.4 to 0.6) |
| Crane idle between lifts, min | 163.7 | 163.7 | 164.5 | +0.8 (-1.4 to 2.7) |

Less waiting on the street is paid for with more driving and more use of the bay that narrows the sidewalk.

**Verifier.** 523 plans were broken on purpose, half of them by the smallest step over a limit. It caught 523 and refused 0 of 59 good plans. This tests the code of the written rules. It cannot show a rule that nobody wrote down.

**Time.** 5 full runs with the model took 6.6 s (median) from opening the case to a plan waiting for approval, 8.2 s at most, for about $0.026 each. On written rules it takes 0.02 s.

## Limits

- No real site has used this. There is no data from a real gate, crane or delivery plan.
- The frames show dump trucks on a hillside site. The detector cannot tell a mixer from a dump truck, so the kind of truck comes from the booking.
- The detector misses many trucks, mostly far away or partly hidden ones. On the validation day it found 15 % of trucks under 40 pixels high and about 75 % of larger ones. Both demo frames are examples where its count is right.
- Training and test images come from different days but from the same cameras. Results at another site will be lower until they are measured there.
- The holding area, the crane chart, the school hours and the unloading times are assumptions, marked in `data/sim/site.json`.
- The live demo replays stored detections. It does not run the detector on a new image.

## Data, licences, earlier work

Everything used is listed in [THIRD_PARTY.md](THIRD_PARTY.md). The SAM 3 wrapper and the blur function come from my earlier project [DumpSpot](https://github.com/hyeongukjeon/dumpspot) (MIT). The rest is new.

The code was written with Claude Code, starting on December 21, 2026, within the hackathon's build window of December 1 to 31.

MIT licence.
