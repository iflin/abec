"""研究地點地圖的資料：把 data/extra/places/ 的地點（經緯度）換算成首頁地形圖的座標，並彙整各地點的發表。

輸入：
  data/extra/places/gazetteer.tsv     地點名冊（place, lon, lat, level…）
  data/extra/places/paper_places.tsv  每篇的研究地點（id, year, place…）
  site/public/story/terrain.json      地形圖範圍（TWD97 / EPSG:3826）
輸出：site/src/data/places.json
  places：[{name, level, lon, lat, u, v, inMap, n, years:[最早, 最晚], ids:[發表 id…]}]
  u、v 為地形圖上的 0–1 座標（西→東、北→南）；範圍外（澎湖、金門、東沙…）inMap=false。

用法：pipeline/.venv/bin/python pipeline/tools/build_places.py
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from pyproj import Transformer

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "data" / "extra" / "places"
OUT = REPO / "site" / "src" / "data" / "places.json"


def tsv(p: Path) -> list[dict]:
    return list(csv.DictReader(p.open(encoding="utf-8"), delimiter="\t"))


def main():
    meta = json.loads((REPO / "site" / "public" / "story" / "terrain.json").read_text(encoding="utf-8"))
    left, bottom, right, top = meta["bounds"]
    to97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
    papers = defaultdict(list)
    for r in tsv(SRC / "paper_places.tsv"):
        papers[r["place"]].append((r["id"], int(r["year"])))
    out = []
    for g in tsv(SRC / "gazetteer.tsv"):
        ps = papers.get(g["place"])
        if not ps or not g["lon"]:
            continue
        lon, lat = float(g["lon"]), float(g["lat"])
        x, y = to97.transform(lon, lat)
        u, v = (x - left) / (right - left), (top - y) / (top - bottom)
        ids = sorted({i for i, _ in ps}, reverse=True)
        years = [y for _, y in ps]
        out.append({
            "name": g["place"], "level": g["level"], "approx": "約略" in g["note"],
            "lon": round(lon, 5), "lat": round(lat, 5), "u": round(u, 5), "v": round(v, 5),
            "inMap": 0 <= u <= 1 and 0 <= v <= 1,
            "n": len(ids), "years": [min(years), max(years)], "ids": ids,
        })
    out.sort(key=lambda d: -d["n"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"places": out}, ensure_ascii=False), encoding="utf-8")
    print(len(out), "個地點；地圖外：", [d["name"] for d in out if not d["inMap"]][:20])


if __name__ == "__main__":
    main()
