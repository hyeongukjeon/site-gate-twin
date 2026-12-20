from __future__ import annotations

import torch
from PIL import Image
from transformers import AutoImageProcessor, DFineForObjectDetection

from prepare import OUT

COCO = {"car": "car", "truck": "truck", "bus": "truck"}


class Detector:
    """The fine-tuned detector, or with base=True the untouched COCO model for comparison."""

    def __init__(self, base: bool = False):
        src = "ustc-community/dfine-small-coco" if base else OUT / "model"
        self.base = base
        self.proc = AutoImageProcessor.from_pretrained(src, size={"height": 544, "width": 960})
        self.model = DFineForObjectDetection.from_pretrained(src).cuda().eval()

    @torch.inference_mode()
    def __call__(self, im: Image.Image, floor: float = 0.05) -> list[dict]:
        x = self.proc(images=im, return_tensors="pt")["pixel_values"].cuda()
        with torch.autocast("cuda", torch.bfloat16):
            out = self.model(pixel_values=x)
        out.logits, out.pred_boxes = out.logits.float(), out.pred_boxes.float()
        r = self.proc.post_process_object_detection(out, threshold=floor, target_sizes=[(im.height, im.width)])[0]
        res = []
        for s, l, b in zip(r["scores"].tolist(), r["labels"].tolist(), r["boxes"].tolist()):
            name = self.model.config.id2label[l]
            name = COCO.get(name) if self.base else name
            if name:
                res.append({"cls": name, "score": round(s, 3), "box": [round(v, 1) for v in b]})
        return dedupe(res)


def iou(a, b) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    i = w * h
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def dedupe(dets: list[dict], limit: float = 0.7) -> list[dict]:
    """The model sometimes gives one vehicle two labels. The stronger one stays."""
    keep = []
    for d in sorted(dets, key=lambda d: -d["score"]):
        if all(iou(d["box"], k["box"]) < limit for k in keep):
            keep.append(d)
    return keep
