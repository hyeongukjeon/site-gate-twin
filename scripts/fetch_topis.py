"""Turn the TOPIS monthly speed workbook into the small hourly profile the City agent uses.

Download "도로별 일자별 통행속도" for one month from https://topis.seoul.go.kr/refRoom/openRefRoom_1.do (no key needed),
put the .xlsx in data/external/topis/ and run:  python scripts/fetch_topis.py
Writes data/sim/road_profile.json: mean weekday speed per hour for one link, with the number of days behind it.
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LINK = 1010014200  # Eulji-ro, Euljiro 1-ga to Euljiro 2-ga


def main():
    src = max((ROOT / "data/external/topis").glob("*.xlsx"), key=lambda p: p.stat().st_mtime)
    d = pd.read_excel(src)
    d = d[(d["링크아이디"] == LINK) & ~d["요일"].isin(["토", "일"])]
    hours = [f"~{h:02d}시" for h in range(1, 25)]
    v = d[hours].apply(pd.to_numeric, errors="coerce")
    r = d.iloc[0]
    out = {
        "link_id": LINK, "road": "Eulji-ro", "from": "Euljiro 1-ga", "to": "Euljiro 2-ga",
        "length_m": int(r["거리"]), "lanes": int(r["차선수"]),
        "period": f"{d['일자'].min()}-{d['일자'].max()}", "weekdays": int(len(d)),
        # column "~14시" is the hour ending at 14:00, so index 13 = 13:00-14:00
        "speed_kmh": [round(float(x), 2) for x in v.mean()],
        "source": "Seoul TOPIS, monthly road speed file",
        "url": "https://topis.seoul.go.kr/refRoom/openRefRoom_1.do",
    }
    (ROOT / "data/sim/road_profile.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
