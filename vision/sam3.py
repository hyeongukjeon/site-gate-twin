"""SAM 3 wrapper and privacy blur.

Reused from the author's earlier project DumpSpot (MIT, https://github.com/hyeongukjeon/dumpspot):
`rle`, `unrle`, `Segmenter` from dumpspot/segment.py and `blur` from dumpspot/publish.py. Only the prompts are new.
"""
from __future__ import annotations

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import Sam3Model, Sam3Processor

MODEL_ID = "facebook/sam3"
PRIVATE = {"head": "human head", "face": "face", "plate": "license plate", "person": "person"}


def rle(mask: np.ndarray) -> list[int]:
    flat = mask.ravel()
    edges = np.flatnonzero(flat[1:] != flat[:-1]) + 1
    runs = np.diff(np.concatenate([[0], edges, [flat.size]])).tolist()
    return [0, *runs] if flat[0] else runs


def unrle(runs: list[int], h: int, w: int) -> np.ndarray:
    vals = np.zeros(len(runs), bool)
    vals[1::2] = True
    return np.repeat(vals, runs).reshape(h, w)


class Segmenter:
    def __init__(self, prompts: dict[str, str], floor: float = 0.25, batch: int = 7) -> None:
        self.prompts, self.floor, self.batch = prompts, floor, batch
        self.proc = Sam3Processor.from_pretrained(MODEL_ID)
        self.model = Sam3Model.from_pretrained(MODEL_ID, dtype=torch.bfloat16).to("cuda").eval()
        tok = self.proc(text=list(prompts.values()), return_tensors="pt", padding=True)
        self.ids, self.att = tok["input_ids"].to("cuda"), tok["attention_mask"].to("cuda")

    @staticmethod
    def repeat(vision, n: int):
        def grow(v):
            if torch.is_tensor(v):
                return v.expand(n, *v.shape[1:]) if v.shape[0] == 1 else v
            return type(v)(grow(x) for x in v) if isinstance(v, (list, tuple)) else v
        return type(vision)(**{k: grow(v) for k, v in vision.items()})

    @torch.inference_mode()
    def __call__(self, image: Image.Image) -> list[dict]:
        x = self.proc(images=image, return_tensors="pt")
        vision = self.model.get_vision_features(pixel_values=x["pixel_values"].to("cuda", torch.bfloat16))
        found, keys = [], list(self.prompts)
        for i in range(0, len(keys), self.batch):
            ids = self.ids[i:i + self.batch]
            res = self.model(vision_embeds=self.repeat(vision, len(ids)), input_ids=ids, attention_mask=self.att[i:i + self.batch])
            posts = self.proc.post_process_instance_segmentation(
                res, threshold=self.floor, mask_threshold=0.5, target_sizes=[(image.height, image.width)] * len(ids))
            for key, post in zip(keys[i:i + self.batch], posts):
                for s, b, m in zip(post["scores"].float().tolist(), post["boxes"].float().tolist(), post["masks"].bool().cpu().numpy()):
                    if m.any():
                        found.append({"cls": key, "score": round(s, 3), "box": [round(v) for v in b], "area": int(m.sum()), "rle": rle(m)})
        return found


def blur(img: np.ndarray, found: list[dict]) -> tuple[np.ndarray, int]:
    h, w = img.shape[:2]
    mask, n = np.zeros((h, w), np.uint8), 0
    for d in found:
        x0, y0, x1, y1 = d["box"]
        if d["cls"] == "person":
            y1 = y0 + max(int((y1 - y0) * 0.22), 6)
            part = unrle(d["rle"], h, w)
            part[y1:] = False
        else:
            part = unrle(d["rle"], h, w)
            part[max(y0, 0):y1, max(x0, 0):x1] = True
        grow = max(3, int(0.25 * min(x1 - x0, y1 - y0)))
        mask |= cv2.dilate(part.astype(np.uint8), np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
        n += d["cls"] != "person"
    k = max(31, w // 24 | 1)
    small = cv2.resize(cv2.resize(img, (w // 24, h // 24), interpolation=cv2.INTER_AREA), (w, h), interpolation=cv2.INTER_LINEAR)
    soft = cv2.GaussianBlur(small, (k | 1, k | 1), 0)
    m = cv2.GaussianBlur(mask.astype(np.float32), (9, 9), 0)[..., None]
    m = np.maximum(m, mask[..., None])
    return (img * (1 - m) + soft * m).astype(np.uint8), n
