"""Make the camera evidence the app shows: detect, mask, blur, crop, and store everything next to the frame.

Both frames come from 6 September 2021, a test day the detector was not trained on.
Output: data/frames/<id>.jpg and <id>.json.  Usage: python vision/build_frames.py
"""
from __future__ import annotations

import json

import cv2
import numpy as np
import torch
from PIL import Image

from detect import Detector, iou
from evaluate import CROP, ZONE
from prepare import ROOT, SRC
from sam3 import PRIVATE, Segmenter, blur, unrle
from split_zip import entries, open_split

FRAMES = {
    "queue_demo": "20210906_rainy/p04/JPEGImages/IPC522_20210906101243_219_p04_rainy_00039.jpg",
    "quiet_demo": "20210906_rainy/p04/JPEGImages/IPC522_20210906101243-1_011_p04_rainy_00000.jpg",
}


def outline(mask: np.ndarray) -> list[list[int]]:
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    return cv2.approxPolyDP(c, 1.2, True)[:, 0].tolist()


def main():
    thr = json.loads((ROOT / "docs/vision_eval.json").read_text(encoding="utf-8"))["models"]["fine-tuned D-FINE small"]["truck"]["threshold"]
    z = open_split(SRC / "Bbox_dataset_classified.zip")
    entries(z)
    det = Detector()
    raw = {k: Image.open(z.open(f"Bbox_dataset_classified/{p}")).convert("RGB") for k, p in FRAMES.items()}
    found = {k: det(im, floor=0.1) for k, im in raw.items()}
    del det
    torch.cuda.empty_cache()
    seg = Segmenter({"vehicle": "truck", "dump": "dump truck", "car": "car", "digger": "excavator", **PRIVATE}, floor=0.2)
    out = ROOT / "data/frames"
    out.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = CROP
    for k, im in raw.items():
        crop = im.crop(CROP)
        masks = seg(crop)
        private = [m for m in masks if m["cls"] in PRIVATE]
        safe, n = blur(np.asarray(crop), private)
        dets = []
        for d in found[k]:
            b = [d["box"][0] - x0, d["box"][1] - y0, d["box"][2] - x0, d["box"][3] - y0]
            b = [max(b[0], 0), max(b[1], 0), min(b[2], x1 - x0), min(b[3], y1 - y0)]
            if b[2] - b[0] < 8 or b[3] - b[1] < 8:
                continue
            best = max((m for m in masks if m["cls"] not in PRIVATE), key=lambda m: iou(b, m["box"]), default=None)
            ok = best and iou(b, best["box"]) > 0.6
            dets.append({"cls": d["cls"], "score": d["score"], "box": [round(v, 1) for v in b],
                         "mask": outline(unrle(best["rle"], crop.height, crop.width)) if ok else None, "mask_score": best["score"] if ok else None})
        Image.fromarray(safe).save(out / f"{k}.jpg", quality=88)
        (out / f"{k}.json").write_text(json.dumps({
            "camera": "Gate 1 (stand-in footage)", "size": [x1 - x0, y1 - y0], "queue_zone": [[a - x0, b - y0] for a, b in ZONE], "threshold": thr, "detections": dets, "blurred_regions": n,
            "detector": "D-FINE small, fine-tuned", "masks": "SAM 3", "original": FRAMES[k].split("/")[-1], "recorded": "2021-09-06",
            "credit": "Na, Shin, Lee, Yun: Development of an AI Dataset for Object Detection at Construction Sites, doi 10.17632/rz8723t6d7.2, CC BY 4.0. Cropped, blurred and annotated."}), encoding="utf-8")
        print(k, n, "regions blurred", [(d["cls"], d["score"], bool(d["mask"])) for d in dets], flush=True)


if __name__ == "__main__":
    main()
