"""Fine-tune D-FINE small (Apache-2.0, COCO weights) on trucks, cars and heavy machines.

Usage: python vision/train.py [--epochs 8] [--batch 4]
Keeps the weights with the best validation loss in outputs/vision/model.
"""
from __future__ import annotations

import argparse
import json
import random
import time

import numpy as np
import torch
from PIL import Image, ImageEnhance
from torch.utils.data import DataLoader, Dataset
from transformers import AutoImageProcessor, DFineForObjectDetection

from prepare import CLASSES, OUT

BASE = "ustc-community/dfine-small-coco"
SIZE = {"height": 544, "width": 960}


class Frames(Dataset):
    def __init__(self, split: str, aug: bool):
        self.rows, self.dir, self.aug = json.loads((OUT / f"{split}.json").read_text(encoding="utf-8")), OUT / split, aug

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        im = Image.open(self.dir / f"{r['stem']}.jpg").convert("RGB")
        box, lab = np.array(r["boxes"], np.float32).reshape(-1, 4), np.array(r["labels"], np.int64)
        if self.aug:
            if random.random() < 0.5:
                im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                box[:, 0] = im.width - box[:, 0] - box[:, 2]
            if random.random() < 0.6:  # random crop, so that trucks are not only seen at one size and place
                s = random.uniform(0.5, 1.0)
                w, h = int(im.width * s), int(im.height * s)
                x, y = random.randint(0, im.width - w), random.randint(0, im.height - h)
                im = im.crop((x, y, x + w, y + h))
                x1, y1 = np.clip(box[:, 0] - x, 0, w), np.clip(box[:, 1] - y, 0, h)
                x2, y2 = np.clip(box[:, 0] + box[:, 2] - x, 0, w), np.clip(box[:, 1] + box[:, 3] - y, 0, h)
                keep = (x2 - x1) * (y2 - y1) > 0.4 * box[:, 2] * box[:, 3]
                box, lab = np.stack([x1, y1, x2 - x1, y2 - y1], 1)[keep], lab[keep]
            for op in (ImageEnhance.Brightness, ImageEnhance.Contrast, ImageEnhance.Color):
                im = op(im).enhance(random.uniform(0.7, 1.3))
        c = box.copy()
        c[:, 0], c[:, 1] = box[:, 0] + box[:, 2] / 2, box[:, 1] + box[:, 3] / 2
        c /= np.array([im.width, im.height, im.width, im.height], np.float32)
        return im, {"class_labels": torch.from_numpy(lab), "boxes": torch.from_numpy(c)}


class Collate:  # a class, because Windows workers cannot receive a nested function
    def __init__(self, proc):
        self.proc = proc

    def __call__(self, batch):
        ims, labels = zip(*batch)
        return self.proc(images=list(ims), return_tensors="pt")["pixel_values"], list(labels)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--accum", type=int, default=2, help="batches per optimiser step")
    ap.add_argument("--cap", type=float, default=1.0, help="share of GPU memory this process may take, so that it never crowds out others")
    a = ap.parse_args()
    torch.cuda.set_per_process_memory_fraction(a.cap)
    random.seed(0); np.random.seed(0); torch.manual_seed(0)
    proc = AutoImageProcessor.from_pretrained(BASE, size=SIZE)
    model = DFineForObjectDetection.from_pretrained(BASE, num_labels=3, id2label=dict(enumerate(CLASSES)), label2id={c: i for i, c in enumerate(CLASSES)},
                                                    ignore_mismatched_sizes=True).cuda()

    collate = Collate(proc)
    tr = DataLoader(Frames("train", True), a.batch, shuffle=True, collate_fn=collate, num_workers=4, drop_last=True, persistent_workers=True)
    va = DataLoader(Frames("val", False), a.batch, collate_fn=collate, num_workers=2, persistent_workers=True)
    back = [p for n, p in model.named_parameters() if "backbone" in n and p.requires_grad]
    rest = [p for n, p in model.named_parameters() if "backbone" not in n and p.requires_grad]
    opt = torch.optim.AdamW([{"params": back, "lr": 2e-5}, {"params": rest, "lr": 1e-4}], weight_decay=1e-4)
    steps = len(tr) * a.epochs // a.accum
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda i: min(1, (i + 1) / 200) * (0.05 + 0.95 * 0.5 * (1 + np.cos(np.pi * i / steps))))
    best, hist = 1e9, []
    for ep in range(a.epochs):
        model.train(); t0, tot = time.time(), 0.0
        for i, (x, y) in enumerate(tr, 1):
            with torch.autocast("cuda", torch.bfloat16):
                loss = model(pixel_values=x.cuda(), labels=[{k: v.cuda() for k, v in t.items()} for t in y]).loss
            (loss / a.accum).backward(); tot += loss.item()
            if i % a.accum == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 0.1)
                opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
            if i % 200 == 0:
                print(f"epoch {ep + 1} {i}/{len(tr)} loss {tot / i:.3f} {(time.time() - t0) / i:.2f} s/step, {torch.cuda.max_memory_allocated() / 2**20:.0f} MB", flush=True)
        model.eval()
        with torch.inference_mode(), torch.autocast("cuda", torch.bfloat16):
            v = float(np.mean([model(pixel_values=x.cuda(), labels=[{k: u.cuda() for k, u in t.items()} for t in y]).loss.item() for x, y in va]))
        hist.append({"epoch": ep + 1, "train_loss": tot / len(tr), "val_loss": v})
        print("epoch", ep + 1, hist[-1], flush=True)
        if v < best:
            best = v
            model.save_pretrained(OUT / "model"); proc.save_pretrained(OUT / "model")
    (OUT / "history.json").write_text(json.dumps(hist, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
