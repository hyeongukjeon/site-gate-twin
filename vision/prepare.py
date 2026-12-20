"""Pick and extract training, validation and test images, split by recording day.

Frames seconds apart are near copies, so images are spread evenly in time within each day and camera, and no
day appears in two splits. The cameras are the same on all days: the test says how the detector does on new
days at this site, not at other sites.

Usage: python vision/prepare.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from split_zip import entries, open_split

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/external/mendeley"
OUT = ROOT / "outputs/vision"
SPLITS = {"train": (["20210826", "20210827", "20210830", "20210902"], 3000), "val": (["20210903"], 400), "test": (["20210906", "20210910"], 1000)}
CLASSES = ["truck", "car", "machine"]
GROUP = {"dumptruck": "truck", "car": "car", "excavator": "machine", "bull_dozer": "machine", "crawler_drill": "machine", "crane": "machine", "fork_lift_truck": "machine"}


def main():
    b = pd.read_parquet(SRC / "boxes.parquet")
    b["clip"] = b.stem.str.extract(r"^(.*)_\d+$")[0]
    z = open_split(SRC / "Bbox_dataset_classified.zip")
    entries(z)
    for split, (days, total) in SPLITS.items():
        im = b[b.date.isin(days)].drop_duplicates("stem").sort_values("stem")
        groups = list(im.groupby(["date", "cam"]))
        left, picked = total, []
        for i, (_, g) in enumerate(sorted(groups, key=lambda x: len(x[1]))):  # small groups first, the rest share what is left
            n = min(len(g), left // (len(groups) - i))
            picked.append(g.iloc[np.linspace(0, len(g) - 1, n).round().astype(int)])
            left -= n
        im = pd.concat(picked).drop_duplicates("stem")
        d = OUT / split
        d.mkdir(parents=True, exist_ok=True)
        rows = []
        for r in im.itertuples():
            p = d / f"{r.stem}.jpg"
            if not p.exists():
                p.write_bytes(z.read(r.path))
            bx = b[(b.stem == r.stem) & b.cls.notna()]
            rows.append({"stem": r.stem, "clip": r.clip, "date": r.date, "cam": r.cam, "w": r.iw, "h": r.ih,
                         "boxes": [[float(x.x), float(x.y), float(x.w), float(x.h)] for x in bx.itertuples()], "labels": [CLASSES.index(GROUP[c]) for c in bx.cls]})
        (OUT / f"{split}.json").write_text(json.dumps(rows), encoding="utf-8")
        n = np.bincount(sum((r["labels"] for r in rows), []), minlength=3)
        print(split, len(rows), "images,", len({r['clip'] for r in rows}), "clips,", dict(zip(CLASSES, n.tolist())), flush=True)


if __name__ == "__main__":
    main()
