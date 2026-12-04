"""首頁第 2 章「走遍臺灣」的地形素材。

來源：內政部不分幅全臺 20 公尺網格數值地形模型（2025 版，政府資料開放授權條款第一版）。
輸出到 site/public/story/：
  terrain-height.bin.gz  網格高度（Uint16，公尺，列優先、由北到南；gzip 壓縮），瀏覽器解壓後生成地形網格
  terrain-tex.webp     地形貼圖：R 光影、G 等高線、B 高度、A 陸地遮罩
                       R 由 Blender（Cycles）烘焙：西北方太陽的投影＋天空光的環境光遮蔽；
                       找不到 Blender 時退回一般山影計算
  terrain-fallback.webp 靜態替代圖（不支援 WebGL 或偏好減少動態時使用）
  terrain.json         網格尺寸、範圍、各屆舉辦地點的網格座標

用法：pipeline/.venv/bin/python pipeline/tools/build_terrain.py [DEM 路徑]
（需要 rasterio、pyproj、numpy、pillow；見 pipeline/README.md）
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.enums import Resampling
from scipy import ndimage

REPO = Path(__file__).resolve().parents[2]
DEFAULT_DEM = Path("/Users/iflin_m4/Desktop/QGIS/圖資/不分幅_全台20MDEM(2025)/DEM_tawiwan_V2025.tif")
# 2025、2024 版在新竹山區同一位置都有一塊無資料區，用較早的全臺 20m DEM 補（同為 TWD97，網格不同，重新取樣對齊）
FALLBACK_DEM = Path("/Users/iflin_m4/Desktop/QGIS/圖資/不分幅_全台及澎湖DEM/dem_20m.tif")
OUT = REPO / "site" / "public" / "story"
CACHE = REPO / "pipeline" / ".cache"
BLENDER = Path(os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))

MESH_W = 200          # 網格寬（頂點數）；高依比例
TEX_W = 720           # 貼圖寬
CONTOUR_STEP = 500    # 等高線間距（公尺）


def _read_raw(dem: Path, width: int):
    with rasterio.open(dem) as d:
        h = round(d.height * width / d.width)
        a = d.read(1, out_shape=(h, width), resampling=Resampling.average).astype(np.float32)
        return a, (np.isfinite(a) & (a > -100) & (a != d.nodata)), d.bounds


def read(dem: Path, width: int):
    a, land, b = _read_raw(dem, width)
    if FALLBACK_DEM.exists():
        from rasterio.transform import from_bounds
        from rasterio.warp import reproject
        fa = np.full(a.shape, np.nan, dtype=np.float32)
        with rasterio.open(FALLBACK_DEM) as d:
            reproject(rasterio.band(d, 1), fa, src_nodata=d.nodata, dst_nodata=np.nan,
                      dst_transform=from_bounds(*b, a.shape[1], a.shape[0]),
                      dst_crs=d.crs, src_crs=d.crs, resampling=Resampling.average)
        fland = np.isfinite(fa) & (fa > -100)
        use = ~land & fland
        # 只補陸地內部的缺漏（避免用舊資料改變海岸線）
        lab, _ = ndimage.label(~land)
        edge = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
        use &= ~np.isin(lab, list(edge))
        a = np.where(use, fa, a)
        land = land | use
    # 原始資料在陸地中有缺漏的區塊（不與海相連的無資料區）：視為陸地，以周圍高度內插補上
    lab, n = ndimage.label(~land)
    border = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
    holes = (lab > 0) & ~np.isin(lab, list(border))
    if holes.any():
        idx = ndimage.distance_transform_edt(holes, return_distances=False, return_indices=True)
        a = np.where(holes, a[tuple(idx)], a)
        filled = a.copy()
        for _ in range(30):  # 平滑補洞處，避免出現平台
            filled = np.where(holes, ndimage.uniform_filter(filled, 5), filled)
        a = filled
        land = land | holes
    a = np.where(land, np.maximum(a, 0), 0)
    return a, land, b


def hillshade(z: np.ndarray, cell: float, az=315.0, alt=40.0, exag=1.6):
    gy, gx = np.gradient(z * exag, cell)
    slope = np.pi / 2 - np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    a, al = np.radians(az), np.radians(alt)
    hs = np.sin(al) * np.sin(slope) + np.cos(al) * np.cos(slope) * np.cos(a - aspect)
    return np.clip(hs, 0, 1)


def baked_light(z: np.ndarray, land: np.ndarray):
    """在 Blender 背景模式烘焙光影（約 1–2 分鐘），回傳 0–1 的光照；沒有 Blender 時回傳 None。"""
    if not BLENDER.exists():
        print("找不到 Blender，改用山影計算（可用環境變數 BLENDER 指定路徑）")
        return None
    CACHE.mkdir(exist_ok=True)
    zp, lp = CACHE / "terrain-z.npy", CACHE / "terrain-light.npy"
    np.save(zp, z.astype(np.float32))
    h, w = z.shape
    subprocess.run([str(BLENDER), "-b", "--factory-startup", "-P", str(REPO / "pipeline/tools/blender_terrain.py"),
                    "--", "bake", str(zp), str(lp), str(w * 2)], check=True, stdout=subprocess.DEVNULL)
    light = np.asarray(Image.fromarray(np.load(lp)).resize((w, h), Image.LANCZOS))
    return np.clip(light / np.percentile(light[land], 99.5), 0, 1)


def contours(z: np.ndarray, land: np.ndarray, step: float):
    band = np.floor(z / step)
    edge = np.zeros_like(z, dtype=bool)
    edge[:, 1:] |= band[:, 1:] != band[:, :-1]
    edge[1:, :] |= band[1:, :] != band[:-1, :]
    # 海岸線
    coast = np.zeros_like(edge)
    coast[:, 1:] |= land[:, 1:] != land[:, :-1]
    coast[1:, :] |= land[1:, :] != land[:-1, :]
    return np.where(coast, 1.0, np.where(edge & land, 0.55, 0.0))


def main():
    dem = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DEM
    OUT.mkdir(parents=True, exist_ok=True)

    # 1. 貼圖
    z, land, b = read(dem, TEX_W)
    cell = (b.right - b.left) / TEX_W
    hs = hillshade(z, cell)
    light = baked_light(z, land)
    if light is not None:
        hs = light  # 以下的貼圖、替代圖、紙面地形都用烘焙光影
    ct = contours(z, land, CONTOUR_STEP)
    zmax = float(z.max())
    rgba = np.stack([
        (hs * 255), (ct * 255), (z / zmax * 255), (land * 255),
    ], axis=-1).astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(OUT / "terrain-tex.webp", lossless=True, method=6)
    # 靜態替代圖：夜林配色的山影
    low, high = np.array([18, 51, 43]), np.array([79, 138, 106])
    base = low + (high - low) * np.clip(z / zmax / 0.8, 0, 1)[..., None]
    col = base * (0.35 + hs[..., None] * 0.9) + np.array([124, 245, 180]) * (ct[..., None] * 0.45)
    fb = np.dstack([np.clip(col, 0, 255), land * 255]).astype(np.uint8)
    Image.fromarray(fb, "RGBA").save(OUT / "terrain-fallback.webp", quality=72, method=6)
    # 標本紙配色的淺色地形（歷屆總覽頁、地點頁用）：灰綠底（平原要和紙色分得開）、山影、細等高線、深色海岸線
    low, high = np.array([200, 214, 186]), np.array([150, 174, 136])
    base = low + (high - low) * np.clip(z / zmax / 0.8, 0, 1)[..., None]
    col = base * (0.80 + hs[..., None] * 0.28) - np.array([60, 50, 60]) * (ct[..., None] * 0.55)
    pp = np.dstack([np.clip(col, 0, 255), land * 255]).astype(np.uint8)
    # 頁面上最寬約 260px 顯示，存成 520px 寬（2 倍）即可；海岸線在縮小後才畫，線寬才會固定
    small = np.asarray(Image.fromarray(pp, "RGBA").resize((520, round(520 * pp.shape[0] / pp.shape[1])), Image.LANCZOS)).copy()
    m = small[..., 3] > 110
    inner = m.copy()
    inner[1:, :] &= m[:-1, :]; inner[:-1, :] &= m[1:, :]; inner[:, 1:] &= m[:, :-1]; inner[:, :-1] &= m[:, 1:]
    edge = m & ~inner
    small[edge, :3] = (92, 116, 88)
    small[edge, 3] = 255
    Image.fromarray(small, "RGBA").save(OUT / "terrain-paper.webp", quality=80, method=6)

    # 2. 網格高度
    zm, landm, _ = read(dem, MESH_W)
    mh, mw = zm.shape
    # gzip（mtime=0 讓內容不變時檔案也不變）：.bin 不會被 Cloudflare 自動壓縮，150 KB → 約 55 KB
    import gzip
    (OUT / "terrain-height.bin.gz").write_bytes(gzip.compress(np.round(zm).astype("<u2").tobytes(), 9, mtime=0))

    # 3. 舉辦地點：經緯度 → TWD97 → 網格座標（0–1，由西到東、由北到南）
    conf = json.loads((REPO / "data" / "conferences.json").read_text(encoding="utf-8"))
    to97 = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
    venues = []
    for c in conf:
        if not c.get("coords"):
            continue
        lat, lng = c["coords"]
        x, y = to97.transform(lng, lat)
        u = (x - b.left) / (b.right - b.left)
        v = (b.top - y) / (b.top - b.bottom)
        venues.append({"year": c["year"], "site": c["site"], "city": c["city"], "u": round(u, 5), "v": round(v, 5)})

    meta = {
        "source": "內政部不分幅全臺 20 公尺網格數值地形模型（2025），政府資料開放授權條款第一版",
        "crs": "EPSG:3826",
        "bounds": [b.left, b.bottom, b.right, b.top],
        "widthMeters": b.right - b.left,
        "heightMeters": b.top - b.bottom,
        "mesh": {"w": mw, "h": mh},
        "maxElevation": round(zmax, 1),
        "contourStep": CONTOUR_STEP,
        "venues": venues,
    }
    (OUT / "terrain.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    for f in ("terrain-tex.webp", "terrain-fallback.webp", "terrain-paper.webp", "terrain-height.bin.gz", "terrain.json"):
        print(f, (OUT / f).stat().st_size // 1024, "KB")
    print("網格", mw, "×", mh, "；最高", zmax, "m；地點", len(venues))


if __name__ == "__main__":
    main()
