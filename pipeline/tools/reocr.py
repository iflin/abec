"""早年掃描摘要集重做 OCR（1995、1998）：前處理多版本 × macOS Vision 多種設定，每頁取最佳結果。

    python3 pipeline/tools/reocr.py 1998        # 轉圖、前處理、OCR（已有結果的頁略過）
    python3 pipeline/tools/reocr.py 1995 --force

為什麼重做：1998 原本的文字是早年手機 App（vFlat）的 OCR，未校對、混有簡體字形；
1995 是當年人工打字的 Word 檔，也有零星錯字。重做的文字只是校對的起點，
最後以人（或 Claude）逐篇對照原稿圖校對後的文字為準（見 data/extra/ocr<年>/proof/）。

提高辨識率的做法：
  1. 解析度：PDF 以 400 dpi 轉灰階（原本 150 dpi 的頁面圖只供網站顯示）；照片保留原始解析度。
  2. 影像前處理，每頁做兩個版本：
       g：灰階＋自動對比（去掉最亮、最暗各 0.5%）
       f：背景攤平——除以大範圍模糊的背景，再拉對比。可以去掉紙張泛黃、陰影、背面透字，
          並讓褪色的字變深（1995 背面透字明顯；1998 有幾頁褪色）
  3. Vision 兩種設定：
       lc：開啟語言校正，並給「自訂詞彙」——該屆的作者姓名、單位、題目詞、物種中文名與學名，
           讓 Vision 在形近字之間選對的字（例如 獼／彌、雛／離）
       raw：關閉語言校正，保留原樣（專有名詞、數字、學名較不會被「校正」錯）
  4. 每頁四個組合（g/f × lc/raw）以「字數 × 平均信心」評分，取最佳者為主要文字，
     其餘版本與舊 OCR（1998 的 vFlat）一併保留，校對時可以對照不同版本的差異。

輸出（data/extra/ocr<年>/v2/）：
  p-NNN.png                   400 dpi 灰階原圖（1998 的 NNN 為 PDF 頁；1995 為照片序號）
  p-NNN.<g|f>-<lc|raw>.tsv    Vision 行框（x, y, w, h 為相對座標，信心、文字）
  p-NNN.best.txt              最佳版本的文字（依版面排成行）；檔頭記採用的版本與評分
PNG 不進 git（.gitignore），OCR 結果進 git。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from abec import config  # noqa: E402

DATA = config.REPO / "data"
RAW = config.REPO.parent / "各屆動物行為研討會資料-2"

SOURCES = {
    1998: ("pdf", RAW / "1998" / "1998動行摘要掃描.pdf", [*range(10, 89), 96, 97, 98]),
    # 照片 26–31 是參加人員名單（姓名、地址、電話），不做 OCR
    1995: ("img", RAW / "1995" / "1995圖檔", list(range(1, 26))),
}

_JXA = r"""
ObjC.import('Vision'); ObjC.import('Foundation');
function run(argv) {
  // argv: 詞彙檔, 語言校正(1/0), 輸出副檔名, 圖檔...
  var words = $.NSString.stringWithContentsOfFileEncodingError(argv[0], 4, null).js.split("\n").filter(function (w) { return w.length > 0; });
  var lc = argv[1] === "1";
  for (var k = 3; k < argv.length; k++) {
    var req = $.VNRecognizeTextRequest.alloc.init;
    req.recognitionLevel = 0;
    req.recognitionLanguages = $(["zh-Hant", "en-US"]);
    req.usesLanguageCorrection = lc;
    if (lc) req.customWords = $(words);
    var h = $.VNImageRequestHandler.alloc.initWithURLOptions($.NSURL.fileURLWithPath(argv[k]), $({}));
    h.performRequestsError($([req]), null);
    var res = req.results, lines = [];
    for (var i = 0; i < res.count; i++) {
      var o = res.objectAtIndex(i), b = o.boundingBox, c = o.topCandidates(1).objectAtIndex(0);
      lines.push([b.origin.x.toFixed(4), (1 - b.origin.y - b.size.height).toFixed(4), b.size.width.toFixed(4),
                  b.size.height.toFixed(4), c.confidence.toFixed(2), c.string.js].join("\t"));
    }
    $(lines.join("\n")).writeToFileAtomicallyEncodingError(argv[k].replace(/\.png$/, argv[2]), true, 4, null);
  }
  return "ok";
}
"""

VARIANTS = ("g", "f")
MODES = (("lc", "1"), ("raw", "0"))


def out_dir(year: int) -> Path:
    return DATA / "extra" / f"ocr{year}" / "v2"


def vocabulary(year: int) -> list[str]:
    """自訂詞彙：該屆（及前後兩屆）的作者、單位、題目中的詞，加上物種名錄的中文名與學名。"""
    recs = json.loads((DATA / "presentations.json").read_text(encoding="utf-8"))
    words: set[str] = set()
    for r in recs:
        if abs(r["year"] - year) > 2:
            continue
        for a in r.get("authors") or []:
            words.add(a["name"])
        for s in re.split(r"[;；、,，\n]", r.get("affiliation") or ""):
            s = re.sub(r"^\d+\s*", "", s.strip())
            if 3 <= len(s) <= 30:
                words.add(s)
        for s in re.split(r"[\s，、：:；;（）()「」]+", r.get("title") or ""):
            if 2 <= len(s) <= 12:
                words.add(s)
    for ln in (DATA / "extra" / "species" / "taxa.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        c = ln.split("\t")
        words.update(x for x in (c[1], c[2]) if x)
    return sorted(w for w in words if not re.search(r"[\t\n]", w))


def render(year: int, force: bool) -> list[Path]:
    from PIL import Image, ImageOps
    kind, src, pages = SOURCES[year]
    d = out_dir(year)
    d.mkdir(parents=True, exist_ok=True)
    out = []
    if kind == "pdf":
        for p in pages:
            png = d / f"p-{p:03d}.png"
            if force or not png.exists():
                subprocess.run(["pdftoppm", "-r", "400", "-gray", "-png", "-f", str(p), "-l", str(p),
                                "-singlefile", str(src), str(png.with_suffix(""))], check=True)
            out.append(png)
    else:
        files = sorted(f for f in src.iterdir() if re.fullmatch(r"1995-\d{5}\.jpe?g", f.name, re.I)
                       and int(f.stem.split("-")[1]) in pages)
        for f in files:
            png = d / f"p-{int(f.stem.split('-')[1]):03d}.png"
            if force or not png.exists():
                ImageOps.exif_transpose(Image.open(f)).convert("L").save(png)
            out.append(png)
    return out


def preprocess(png: Path, force: bool) -> dict[str, Path]:
    from PIL import Image, ImageFilter, ImageOps
    out = {}
    im = None
    for v in VARIANTS:
        dest = png.with_name(f"{png.stem}.{v}.png")
        out[v] = dest
        if dest.exists() and not force:
            continue
        im = im or Image.open(png).convert("L")
        if v == "g":
            ImageOps.autocontrast(im, cutoff=0.5).save(dest)
        else:
            # 背景攤平：背景 = 縮小後取局部最亮再模糊（字被抹掉，只剩紙色與陰影）；原圖 / 背景 → 白底
            import numpy as np
            bg = im.resize((max(1, im.width // 8), max(1, im.height // 8))).filter(ImageFilter.MaxFilter(5)) \
                   .filter(ImageFilter.GaussianBlur(6)).resize(im.size)
            a = np.asarray(im, dtype=np.float32) / np.maximum(np.asarray(bg, dtype=np.float32), 1) * 255
            # 透字與泛黃的灰（攤平後 215 以上）壓成白，字的灰拉深
            a = np.where(a > 215, 255, a * 255 / 215)
            flat = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
            ImageOps.autocontrast(flat, cutoff=0.3).save(dest)
    return out


def read_tsv(p: Path) -> list[dict]:
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        x, y, w, h, c, t = ln.split("\t", 5)
        out.append({"x": float(x), "y": float(y), "w": float(w), "h": float(h), "c": float(c), "t": t})
    return out


def score(lines: list[dict]) -> float:
    n = sum(len(l["t"]) for l in lines)
    return sum(len(l["t"]) * l["c"] for l in lines) / max(n, 1) * min(n, 2000) ** 0.5 if n else 0.0


def layout(lines: list[dict]) -> list[str]:
    """Vision 行框 → 由上而下的行（同一高度的框接成一行，中間依距離空格）。"""
    rows: list[list[dict]] = []
    for l in sorted(lines, key=lambda l: (l["y"] + l["h"] / 2, l["x"])):
        mid = l["y"] + l["h"] / 2
        if rows and abs(mid - (rows[-1][0]["y"] + rows[-1][0]["h"] / 2)) < 0.5 * l["h"]:
            rows[-1].append(l)
        else:
            rows.append([l])
    out = []
    for r in rows:
        r.sort(key=lambda l: l["x"])
        s = r[0]["t"]
        for a, b in zip(r, r[1:]):
            s += ("   " if b["x"] - (a["x"] + a["w"]) > 0.04 else " ") + b["t"]
        out.append(s)
    return out


def run(year: int, force: bool):
    d = out_dir(year)
    pngs = render(year, force)
    vocab = d / "_vocab.txt"
    words = vocabulary(year)
    vocab.write_text("\n".join(words) + "\n", encoding="utf-8")
    js = d / "_ocr.js"
    js.write_text(_JXA, encoding="utf-8")
    variants = {p: preprocess(p, force) for p in pngs}
    for mode, flag in MODES:
        for v in VARIANTS:
            ext = f".{v}-{mode}.tsv"
            todo = [str(variants[p][v]) for p in pngs if force or not (d / f"{p.stem}{ext}").exists()]
            for i in range(0, len(todo), 10):
                subprocess.run(["osascript", "-l", "JavaScript", str(js), str(vocab), flag, ext, *todo[i:i + 10]],
                               check=True, stdout=subprocess.DEVNULL)
            # Vision 以輸入檔名決定輸出檔名（p-NNN.g.png → p-NNN.g<ext>）；改成 p-NNN<ext>
            for p in pngs:
                tmp = d / f"{p.stem}.{v}{ext}"
                if tmp.exists():
                    tmp.replace(d / f"{p.stem}{ext}")
        print(f"{year}：{mode} 完成", flush=True)
    js.unlink()
    picks = {}
    for p in pngs:
        cands = {f"{v}-{m}": read_tsv(d / f"{p.stem}.{v}-{m}.tsv") for v in VARIANTS for m, _ in MODES}
        best = max(cands, key=lambda k: score(cands[k]))
        picks[best] = picks.get(best, 0) + 1
        sc = "、".join(f"{k} {score(v):.0f}" for k, v in cands.items())
        (d / f"{p.stem}.best.txt").write_text(
            f"# 採用 {best}（評分：{sc}）\n---\n" + "\n".join(layout(cands[best])) + "\n", encoding="utf-8")
    print(f"{year}：{len(pngs)} 頁；採用版本 {picks}；自訂詞彙 {len(words)} 個")


if __name__ == "__main__":
    years = [int(a) for a in sys.argv[1:] if a.isdigit()]
    for y in years:
        run(y, "--force" in sys.argv)
