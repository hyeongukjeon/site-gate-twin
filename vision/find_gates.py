"""Look for construction site entrances in the author's own street footage (frames from DumpSpot).

Nothing here is published. It writes a ranked list and a contact sheet to outputs/gates/ for the author to choose from.
Usage: python vision/find_gates.py <folder with frames>
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

from prepare import ROOT
from sam3 import Segmenter

PROMPTS = {"gate": "construction site gate", "fence": "construction fence", "dump": "dump truck", "mixer": "concrete mixer truck", "cone": "traffic cone", "flagger": "flagger"}
WEIGHT = {"gate": 1.0, "fence": 0.6, "dump": 1.0, "mixer": 1.4, "cone": 0.3, "flagger": 0.8}


def score(found: list[dict]) -> float:
    best = {}
    for d in found:
        best[d["cls"]] = max(best.get(d["cls"], 0), d["score"])
    return round(sum(WEIGHT[k] * v for k, v in best.items() if v >= 0.4), 3)


def main():
    src, out = Path(sys.argv[1]), ROOT / "outputs/gates"
    out.mkdir(parents=True, exist_ok=True)
    log = out / "found.jsonl"
    done = {json.loads(x)["frame"]: 1 for x in log.open(encoding="utf-8")} if log.exists() else {}
    todo = [p for p in sorted(src.glob("*.jpg")) if p.stem not in done]
    seg, t0 = Segmenter(PROMPTS, floor=0.3), time.time()
    with log.open("a", encoding="utf-8") as f:
        for n, p in enumerate(todo, 1):
            found = [{k: d[k] for k in ("cls", "score", "box", "area")} for d in seg(Image.open(p).convert("RGB"))]
            f.write(json.dumps({"frame": p.stem, "score": score(found), "found": found}) + "\n"); f.flush()
            if n % 200 == 0:
                print(f"{n}/{len(todo)} {(time.time() - t0) / n:.2f} s/frame", flush=True)
    sheet(src, out)


def sheet(src: Path, out: Path, top: int = 24):
    rows = sorted((json.loads(x) for x in (out / "found.jsonl").open(encoding="utf-8")), key=lambda r: -r["score"])
    pick, seen = [], {}
    for r in rows:  # at most two frames from the same recording
        rec = r["frame"].split("_f")[0]
        if seen.get(rec, 0) < 2:
            seen[rec] = seen.get(rec, 0) + 1
            pick.append(r)
        if len(pick) == top:
            break
    W, H = 420, 420
    im = Image.new("RGB", (W * 6, H * ((len(pick) + 5) // 6)), "white")
    for i, r in enumerate(pick):
        p = Image.open(src / f"{r['frame']}.jpg").convert("RGB")
        dr = ImageDraw.Draw(p)
        for d in r["found"]:
            if d["score"] >= 0.4:
                dr.rectangle(d["box"], outline="yellow", width=4); dr.text((d["box"][0] + 4, d["box"][1] + 4), f"{d['cls']} {d['score']:.2f}", fill="yellow", font_size=28)
        p.thumbnail((W - 6, H - 30))
        x, y = (i % 6) * W, (i // 6) * H
        im.paste(p, (x + 3, y + 26)); ImageDraw.Draw(im).text((x + 5, y + 3), f"{i + 1}. {r['frame']}  {r['score']}", fill="black", font_size=18)
    im.save(out / "candidates.jpg", quality=88)
    (out / "candidates.json").write_text(json.dumps([{k: r[k] for k in ("frame", "score")} for r in pick], indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
