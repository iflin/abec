"""歷屆封面牆：從原始資料挑出各屆的封面（或 logo），縮成網頁用的小圖。

清單：data/extra/covers.tsv（逐年列出候選，最佳的排第一；quality 為 good/ok/poor）。
每年取第一個 quality 不是 poor 的候選。PDF 取指定頁（pdftoppm）。
輸出：site/public/covers/<年>.webp（寬 480px）與 site/src/data/covers.json（年份、說明、來源類型）。

用法：pipeline/.venv/bin/python pipeline/tools/build_covers.py
需要：pillow、poppler（pdftoppm）
"""

from __future__ import annotations

import csv
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

REPO = Path(__file__).resolve().parents[2]
WORK = REPO.parent  # 原始資料夾（各屆動物行為研討會資料-1、-2、2026CABE for AI）所在處
LIST = REPO / "data" / "extra" / "covers.tsv"
OUT = REPO / "site" / "public" / "covers"
META = REPO / "site" / "src" / "data" / "covers.json"
WIDTH = 480
# 原始掃描方向錯誤，需要旋轉的檔案（相對路徑 → 角度）
ROTATE: dict[str, int] = {}
# 不用的年份：2011 的「封面」其實是刊登論文集的《生物科學》期刊跨頁，不是大會設計
SKIP = {2011}
# 裁切（左、上、右、下的比例）：1986 專集封面左上角有手寫字
CROP: dict[int, tuple[float, float, float, float]] = {1986: (0, 0.09, 1, 1)}


def load(row: dict) -> Image.Image:
    src = WORK / row["source_path"]
    if src.suffix.lower() == ".pdf":
        with tempfile.TemporaryDirectory() as td:
            page = row.get("page") or "1"
            subprocess.run(["pdftoppm", "-f", page, "-l", page, "-r", "110", "-png", str(src), f"{td}/p"], check=True)
            im = Image.open(next(Path(td).glob("p*.png")))
            im.load()
            return im
    im = Image.open(src)
    im = ImageOps.exif_transpose(im)
    return im


def main():
    rows = list(csv.DictReader(LIST.open(encoding="utf-8"), delimiter="\t"))
    best: dict[int, dict] = {}
    for r in rows:
        y = int(r["year"])
        if y not in best and y not in SKIP and r["quality"] != "poor":
            best[y] = r
    OUT.mkdir(parents=True, exist_ok=True)
    META.parent.mkdir(parents=True, exist_ok=True)
    meta = []
    for y, r in sorted(best.items()):
        im = load(r)
        if r["source_path"] in ROTATE:
            im = im.rotate(ROTATE[r["source_path"]], expand=True)
        if y in CROP:
            l, t, rr, b = CROP[y]
            im = im.crop((round(im.width * l), round(im.height * t), round(im.width * rr), round(im.height * b)))
        if im.mode == "CMYK":
            im = im.convert("RGB")
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
            im = Image.alpha_composite(bg, im).convert("RGB")
        im = im.convert("RGB")
        h = round(im.height * WIDTH / im.width)
        im = im.resize((WIDTH, h), Image.LANCZOS)
        im.save(OUT / f"{y}.webp", quality=74, method=6)
        meta.append({"year": y, "kind": r["kind"], "w": WIDTH, "h": h, "note": r["note"].split("；")[0]})
        print(y, r["kind"], f"{WIDTH}×{h}", (OUT / f"{y}.webp").stat().st_size // 1024, "KB")
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("共", len(meta), "屆")


if __name__ == "__main__":
    main()
