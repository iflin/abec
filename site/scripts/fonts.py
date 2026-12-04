"""依網站實際用字，把中文字型重新切成少量的 woff2 子集（由 scripts/fonts.mjs 呼叫）。

@fontsource 的中文字型依 Google Fonts 的方式切成一百多片，一頁常常要載入幾十片、整站部署四百多個檔。
這裡把同一字重的所有切片合併回完整字型，再依「網站用字的出現頻率」重新分片：
  第 0 片：ASCII、標點與最常用的字（大多數頁面只需要這一片加上少數幾片）
  之後每片約 CHUNK 字
另外把 IBM Plex Mono 的「0」去掉中間的點（小字時帶點的 0 很像 8），並依 OFL 改用不同的字族名稱。

用法：python3 scripts/fonts.py <輸出資料夾>
需要 fontTools 與 brotli（pip install fonttools brotli）。
"""

from __future__ import annotations

import glob
import hashlib
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

from fontTools.merge import Merger
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont

SITE = Path(__file__).resolve().parent.parent
FS = SITE / "node_modules" / "@fontsource"
DATA = SITE.parent / "data"
CACHE = SITE / "node_modules" / ".cache" / "fonts"
VERSION = 4  # 改了切片規則時遞增，讓快取失效

# (CSS 字族, @fontsource 套件, 字重, font-display)
# 只自架宋體（標題用）；內文黑體改用系統字（蘋方、微軟正黑體等，見 styles/global.css 的 --sans），
# 每頁省下約 0.5–1.5 MB。
FACES = [
    ("Noto Serif TC", "noto-serif-tc", 400, "swap"),
    ("Noto Serif TC", "noto-serif-tc", 700, "swap"),
]
FIRST = 360   # 第 0 片的漢字數（越小首屏越快；其餘依需要載入）
CHUNK = 150   # 之後每片的字數：罕用字（人名、物種）才不會為了一個字載入一大片


def corpus() -> Counter:
    """網站會出現的字與權重：介面文字最重、題目與人名其次、摘要最輕。"""
    c: Counter = Counter()
    for f in list((SITE / "src").rglob("*")):
        if f.suffix in {".astro", ".ts", ".md", ".json", ".mjs"} and f.is_file():
            for ch in f.read_text(encoding="utf-8", errors="ignore"):
                c[ch] += 40
    def load(name):
        p = DATA / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    for p in load("presentations.json"):
        for k, w in (("title", 6), ("affiliation", 2), ("session", 3), ("abstract", 1), ("abstract_en", 1)):
            v = p.get(k)
            if isinstance(v, str):
                for ch in v:
                    c[ch] += w
        for a in p.get("authors", []):
            for ch in a.get("name", ""):
                c[ch] += 6
    for name in ("conferences.json", "people.json", "institutions.json", "groups.json"):
        for ch in json.dumps(load(name), ensure_ascii=False):
            c[ch] += 2
    return c


def chunks(c: Counter) -> list[list[int]]:
    base = set(range(0x20, 0x7F)) | set(range(0xA0, 0x180)) | set(range(0x2000, 0x2070)) | set(range(0x3000, 0x3040)) | set(range(0xFF00, 0xFFF0))
    rest = [ord(ch) for ch, _ in c.most_common() if ord(ch) not in base and ord(ch) >= 0x20 and not 0xD800 <= ord(ch) <= 0xDFFF]
    out = [sorted(base | set(rest[:FIRST]))]
    for i in range(FIRST, len(rest), CHUNK):
        out.append(sorted(rest[i:i + CHUNK]))
    return out


def unicode_range(cps: list[int]) -> str:
    runs, start, prev = [], cps[0], cps[0]
    for cp in cps[1:] + [None]:
        if cp is not None and cp == prev + 1:
            prev = cp
            continue
        runs.append(f"U+{start:X}" if start == prev else f"U+{start:X}-{prev:X}")
        if cp is not None:
            start = prev = cp
    return ",".join(runs)


def merged(pkg: str, weight: int) -> TTFont:
    files = sorted(glob.glob(str(FS / pkg / "files" / f"{pkg}-*-{weight}-normal.woff2")))
    font = Merger().merge(files)
    return font


def subset(font_path: Path, cps: list[int], out: Path):
    opt = Options()
    opt.flavor = "woff2"
    opt.layout_features = ["*"]
    opt.name_IDs = ["*"]
    opt.notdef_outline = True
    font = TTFont(font_path)
    s = Subsetter(opt)
    s.populate(unicodes=cps)
    s.subset(font)
    font.flavor = "woff2"
    font.save(out)


def plain_zero_mono(out: Path):
    """IBM Plex Mono 400（拉丁）：去掉「0」中間的點，字族改名為 ABEC Mono。"""
    src = FS / "ibm-plex-mono" / "files" / "ibm-plex-mono-latin-400-normal.woff2"
    f = TTFont(src)
    glyf = f["glyf"]
    for name in ("zero",):
        g = glyf[name]
        coords, ends, flags = g.getCoordinates(glyf)
        starts = [0] + [e + 1 for e in ends[:-1]]
        boxes = []
        for s, e in zip(starts, ends):
            xs = [coords[i][0] for i in range(s, e + 1)]
            ys = [coords[i][1] for i in range(s, e + 1)]
            boxes.append((max(xs) - min(xs)) * (max(ys) - min(ys)))
        if len(boxes) >= 3:  # 外圈、內圈、中間的點：刪掉面積最小的那一圈
            drop = boxes.index(min(boxes))
            keep = [i for i in range(len(ends)) if i != drop]
            from fontTools.pens.ttGlyphPen import TTGlyphPen
            from fontTools.pens.recordingPen import RecordingPen
            rec = RecordingPen()
            g.draw(rec, glyf)
            # 依 closePath 切出各輪廓，略過要刪的那一圈
            contours, cur = [], []
            for op in rec.value:
                cur.append(op)
                if op[0] in ("closePath", "endPath"):
                    contours.append(cur)
                    cur = []
            pen = TTGlyphPen(f.getGlyphSet())
            for i in keep:
                for op, args in contours[i]:
                    getattr(pen, op)(*args)
            glyf[name] = pen.glyph()
    for rec in f["name"].names:
        if rec.nameID in (1, 4, 16):
            rec.string = "ABEC Mono"
        elif rec.nameID == 6:
            rec.string = "ABECMono-Regular"
    f.flavor = "woff2"
    f.save(out)


def hashed(p: Path) -> str:
    """檔名加上內容雜湊（可設長期快取，見 scripts/postbuild.mjs 的 _headers），回傳新檔名。"""
    h = hashlib.sha256(p.read_bytes()).hexdigest()[:10]
    new = p.with_name(f"{p.stem}.{h}{p.suffix}")
    p.rename(new)
    return new.name


def main():
    out = Path(sys.argv[1])
    c = corpus()
    parts = chunks(c)
    key = hashlib.sha256(json.dumps([VERSION, FACES, parts]).encode()).hexdigest()[:16]
    cache = CACHE / key
    if not (cache / "fonts.css").exists():
        shutil.rmtree(CACHE, ignore_errors=True)
        (cache / "files").mkdir(parents=True)
        css = ["/* 由 scripts/fonts.py 產生（依網站用字重新分片），請勿手動編輯 */"]
        for fam, pkg, w, display in FACES:
            full = cache / f"{pkg}-{w}.ttf"
            merged(pkg, w).save(full)
            for i, cps in enumerate(parts):
                tmp = cache / "files" / f"{pkg}-{w}-{i}.woff2"
                subset(full, cps, tmp)
                name = hashed(tmp)
                css.append(f"@font-face{{font-family:'{fam}';font-style:normal;font-weight:{w};font-display:{display};"
                           f"src:url(files/{name}) format('woff2');unicode-range:{unicode_range(cps)}}}")
            full.unlink()
        plain_zero_mono(cache / "files" / "abec-mono-400.woff2")
        mono = hashed(cache / "files" / "abec-mono-400.woff2")
        css.append("@font-face{font-family:'ABEC Mono';font-style:normal;font-weight:400;font-display:swap;"
                   f"src:url(files/{mono}) format('woff2');unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}}")
        (cache / "fonts.css").write_text("\n".join(css) + "\n", encoding="utf-8")
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(cache, out)
    n = len(list((out / "files").iterdir()))
    size = sum(p.stat().st_size for p in (out / "files").iterdir())
    print(f"字型：{len(FACES)} 組中文字型 × {len(parts)} 片＋等寬 1 個，共 {n} 個 woff2、{size / 1e6:.1f} MB → {out}/")


if __name__ == "__main__":
    main()
