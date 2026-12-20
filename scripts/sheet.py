import io, sys
import pandas as pd
from PIL import Image, ImageDraw
from split_zip import entries, open_split
d = pd.read_parquet('data/external/mendeley/boxes.parquet')
print(d.pivot_table(index='cls', columns='date', values='x', aggfunc='count', fill_value=0).to_string())
print(d.groupby(['date', 'cam']).stem.nunique().unstack(fill_value=0)); print(d.drop_duplicates('stem').iw.value_counts())
z = open_split('data/external/mendeley/Bbox_dataset_classified.zip'); entries(z)
pick = []
for c in ['p01', 'p03', 'p04', 'p08']:
    s = d[d.cam == c].drop_duplicates('stem').sort_values('stem'); pick += list(s.iloc[[0, len(s)//3, 2*len(s)//3, len(s)-1]].itertuples())
W, H = 480, 270; sh = Image.new('RGB', (W*4, H*4))
for k, r in enumerate(pick):
    im = Image.open(io.BytesIO(z.read(r.path))).convert('RGB'); dr = ImageDraw.Draw(im)
    for b in d[d.stem == r.stem].itertuples():
        if b.cls is None: continue
        dr.rectangle([b.x, b.y, b.x+b.w, b.y+b.h], outline='yellow', width=4); dr.text((b.x, b.y-22), str(b.cls), fill='cyan', font_size=24)
    dr.text((10, 10), f'{r.date} {r.cam}', fill='red', font_size=50)
    sh.paste(im.resize((W, H)), ((k % 4)*W, (k//4)*H))
sh.save('data/external/mendeley/sheet.jpg', quality=85)
