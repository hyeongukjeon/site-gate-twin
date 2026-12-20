"""Index every annotation in the published archive part: one row per box, to data/external/mendeley/boxes.parquet."""
import json
from pathlib import Path

import pandas as pd

from split_zip import entries, open_split

D = Path(__file__).resolve().parents[1] / "data/external/mendeley"


def main():
    z = open_split(D / "Bbox_dataset_classified.zip")
    n = entries(z)
    images = {Path(i.filename).stem: i.filename for i in n if i.filename.endswith(".jpg")}
    rows = []
    for i in n:
        if not i.filename.endswith(".json"):
            continue
        a = json.loads(z.read(i))
        stem = Path(i.filename).stem
        if stem not in images:
            continue
        _, day, cam, *_ = i.filename.split("/")
        names = {c["id"]: c["name"] for c in a["categories"]}
        im = a["images"][0]
        for b in a["annotations"] or [None]:
            x, y, w, h = b["bbox"] if b else (0, 0, 0, 0)
            rows.append((stem, images[stem], day[:8], day[9:], cam, im["width"], im["height"], names[b["category_id"]] if b else None, x, y, w, h))
    df = pd.DataFrame(rows, columns="stem path date weather cam iw ih cls x y w h".split())
    df.to_parquet(D / "boxes.parquet")
    print(df.stem.nunique(), "images", len(df), "boxes")


if __name__ == "__main__":
    main()
