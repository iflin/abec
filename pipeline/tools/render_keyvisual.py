"""主視覺：用 Blender（Cycles）算出夜色中的臺灣地形與各屆光柱。

輸出 site/public/og/keyvisual.webp（2400×1260）與 keyvisual-1200.webp，作為社群分享圖的底圖（scripts/og.mjs 疊上文字）
與關於頁的頁首圖。

用法：pipeline/.venv/bin/python pipeline/tools/render_keyvisual.py [--preview]
（--preview：低解析度、低取樣，用來調構圖）
"""

from __future__ import annotations

import json
import sys
from collections import Counter

import numpy as np
from PIL import Image

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import build_terrain as bt  # noqa: E402
import subprocess  # noqa: E402

OUT = bt.REPO / "site" / "public" / "og"


def bloom(im: Image.Image) -> Image.Image:
    """光柱的光暈：取亮部模糊後疊加回去。"""
    from PIL import ImageChops, ImageFilter
    a = np.asarray(im).astype(np.float32)
    bright = np.clip(a - 150, 0, 255) * 1.6
    glow = Image.fromarray(bright.astype(np.uint8)).filter(ImageFilter.GaussianBlur(im.width / 90))
    return ImageChops.add(im, glow)


def main():
    preview = "--preview" in sys.argv
    bt.CACHE.mkdir(exist_ok=True)
    zp = bt.CACHE / "keyvisual-z.npy"
    if not zp.exists():
        z, _, _ = bt.read(bt.DEFAULT_DEM, 1080)
        np.save(zp, z.astype(np.float32))
    meta = json.loads((bt.OUT / "terrain.json").read_text(encoding="utf-8"))
    pres = json.loads((bt.REPO / "data" / "presentations.json").read_text(encoding="utf-8"))
    n = Counter(p["year"] for p in pres)
    venues = [{**v, "n": n.get(v["year"], 0)} for v in meta["venues"]]
    vp = bt.CACHE / "keyvisual-venues.json"
    vp.write_text(json.dumps(venues, ensure_ascii=False), encoding="utf-8")
    w, h = (800, 420) if preview else (2400, 1260)
    png = bt.CACHE / ("keyvisual-preview.png" if preview else "keyvisual.png")
    subprocess.run([str(bt.BLENDER), "-b", "--factory-startup", "-P", str(bt.REPO / "pipeline/tools/blender_terrain.py"),
                    "--", "render", str(zp), str(vp), str(png), str(w), str(h), "24" if preview else "256"],
                   check=True, stdout=subprocess.DEVNULL)
    im = bloom(Image.open(png).convert("RGB"))
    if preview:
        im.save(png)
        print(png)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    im.save(OUT / "keyvisual.webp", quality=82, method=6)
    # 手機與一般螢幕用的 1200px 版（關於頁的 srcset）
    im.resize((1200, 630), Image.LANCZOS).save(OUT / "keyvisual-1200.webp", quality=80, method=6)
    for f in ("keyvisual.webp", "keyvisual-1200.webp"):
        print(f, (OUT / f).stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
