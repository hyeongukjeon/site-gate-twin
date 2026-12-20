"""Score the detector on recording days it never saw, next to the untouched COCO model.

The score threshold is chosen on the validation day only. Frames from one clip look alike, so the 95 %
intervals resample whole clips, not frames. Writes docs/vision_eval.json.

Usage: python vision/evaluate.py
"""
from __future__ import annotations

import json
import sys

import numpy as np
from PIL import Image

from detect import Detector, iou
from prepare import CLASSES, OUT, ROOT

sys.path.insert(0, str(ROOT))
from sitegate.evidence import inside  # noqa: E402

# the haul-road entrance in camera p04, full-frame pixels (the demo shows the crop from y=540)
ZONE = [[0, 840], [300, 870], [500, 885], [560, 920], [540, 1081], [230, 1081], [190, 980], [0, 980]]
CROP = (0, 540, 960, 1080)


def predict(det: Detector, split: str) -> list[dict]:
    rows = json.loads((OUT / f"{split}.json").read_text(encoding="utf-8"))
    for i, r in enumerate(rows, 1):
        r["pred"] = det(Image.open(OUT / split / f"{r['stem']}.jpg").convert("RGB"))
        if i % 200 == 0:
            print(split, i, "/", len(rows), flush=True)
    return rows


def match(r: dict, cls: str, thr: float) -> tuple[int, int, int]:
    gt = [[x, y, x + w, y + h] for (x, y, w, h), l in zip(r["boxes"], r["labels"]) if CLASSES[l] == cls]
    tp = fp = 0
    for p in sorted((p for p in r["pred"] if p["cls"] == cls and p["score"] >= thr), key=lambda p: -p["score"]):
        best = max(range(len(gt)), key=lambda i: iou(p["box"], gt[i]), default=None)
        if best is not None and iou(p["box"], gt[best]) >= 0.5:
            gt.pop(best); tp += 1
        else:
            fp += 1
    return tp, fp, len(gt)


def pr(c) -> tuple[float, float]:
    tp, fp, fn = c
    return tp / max(tp + fp, 1), tp / max(tp + fn, 1)


def best_threshold(rows, cls) -> float:
    def f1(t):
        p, r = pr(np.sum([match(x, cls, t) for x in rows], 0))
        return 2 * p * r / max(p + r, 1e-9)
    return max([round(t, 2) for t in np.arange(0.1, 0.9, 0.05)], key=f1)


def interval(per_clip: np.ndarray, fn, n=2000) -> list[float]:
    rng = np.random.default_rng(0)
    v = [fn(per_clip[rng.integers(0, len(per_clip), len(per_clip))].sum(0)) for _ in range(n)]
    return [round(float(q), 3) for q in np.percentile(v, [2.5, 97.5])]


def in_zone(box) -> bool:
    return inside((box[0] + box[2]) / 2, box[3], ZONE)


def main():
    out = {"dataset": "Na et al., doi 10.17632/rz8723t6d7.2, CC BY 4.0 (published part of the archive)", "iou": 0.5,
           "test_days": ["2021-09-06", "2021-09-10"], "models": {}}
    for name, base in (("fine-tuned D-FINE small", False), ("COCO D-FINE small, not fine-tuned", True)):
        det = Detector(base)
        val, test = predict(det, "val"), predict(det, "test")
        clips = sorted({r["clip"] for r in test})
        res = {}
        for c in CLASSES:
            if base and c == "machine":
                continue  # COCO has no such class
            thr = best_threshold(val, c)
            per = np.array([np.sum([match(r, c, thr) for r in test if r["clip"] == k], 0) for k in clips])
            p, r = pr(per.sum(0))
            res[c] = {"threshold": thr, "objects": int(per.sum(0)[0] + per.sum(0)[2]), "precision": round(p, 3), "precision_ci": interval(per, lambda x: pr(x)[0]),
                      "recall": round(r, 3), "recall_ci": interval(per, lambda x: pr(x)[1])}
        # what the Gate Vision agent needs: the number of trucks in the queue zone
        q = [r for r in test if r["cam"] == "p04"]
        thr = res["truck"]["threshold"]
        truth = np.array([sum(CLASSES[l] == "truck" and in_zone([x, y, x + w, y + h]) for (x, y, w, h), l in zip(r["boxes"], r["labels"])) for r in q])
        guess = np.array([sum(p["cls"] == "truck" and p["score"] >= thr and in_zone(p["box"]) for p in r["pred"]) for r in q])
        over_t, over_g = truth >= 2, guess >= 2
        res["queue_zone"] = {"frames": len(q), "exact_count": round(float((truth == guess).mean()), 3), "mean_abs_error": round(float(abs(truth - guess).mean()), 3),
                             "two_or_more": {"true": int(over_t.sum()), "found": int((over_t & over_g).sum()), "false_alarms": int((~over_t & over_g).sum())}}
        out["models"][name] = {"images": len(test), "clips": len(clips), **res}
        print(name, json.dumps(out["models"][name], indent=1), flush=True)
        del det
    (ROOT / "docs/vision_eval.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
