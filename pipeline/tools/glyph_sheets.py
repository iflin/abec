"""產出待人工（或 AI 看圖）判讀的字形圖表：python3 pipeline/tools/glyph_sheets.py 2011

挑出對照表中不確定的字形（pdfglyph.uncertain），以及合併時改用主總表寫法的人名，
在 PDF 中裁出含上下文的圖（300 dpi，向量字放大不失真），每 10 張拼成一張圖表：
  pipeline/.glyph_sheets/<年>/sheet_01.png …   圖上只有編號
  pipeline/.glyph_sheets/<年>/index.tsv          編號、字型、字形、目前解碼、依據、頁碼
判讀後把結果寫進 pipeline/abec/sources/cidmaps/<年>.overrides.json（格式見 pdfglyph.py）。
已寫進 overrides 的字形（含確認無誤者）不會再出現在圖表中。
"""

from __future__ import annotations

import json
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pdfplumber  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from abec import config  # noqa: E402
from abec.sources import pdfglyph as G  # noqa: E402

SOURCES = {2011: ("raw_main", "2011/2011-論文集.pdf"), 2012: ("raw_extra", "2012/2012摘要集.pdf")}
OUT = config.PIPELINE / ".glyph_sheets"
_CID = re.compile(r"\(cid:(\d+)\)")
PER_SHEET = 10


def _font(size):
    for p in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _crop(page, box, res=300, mark=None):
    """裁圖；mark 為目標字元，以紅框標示。"""
    x0, top, x1, bottom = box
    box = (max(0, x0), max(0, top), min(page.width, x1), min(page.height, bottom))
    img = page.crop(box).to_image(resolution=res).original.convert("RGB")
    if mark:
        k = res / 72
        ImageDraw.Draw(img).rectangle(((mark["x0"] - box[0]) * k - 3, (mark["top"] - box[1]) * k - 3,
                                       (mark["x1"] - box[0]) * k + 3, (mark["bottom"] - box[1]) * k + 3),
                                      outline="red", width=3)
    return img


def _is_index(page) -> bool:
    return len(re.findall(r"\b[OP][A-Z0-9]-\d{2}\b", page.extract_text() or "")) >= 10


def collect(year):
    cfg = config.load()
    root_key, rel = SOURCES[year]
    path = config.path(cfg["sources"][root_key]) / rel
    data = json.loads((G.CIDMAPS / f"{year}.json").read_text(encoding="utf-8"))["fonts"]
    over = G.load_overrides(year)
    want = {(f, int(g)): v for f, gs in data.items() for g, v in gs.items()
            if G.uncertain(v) and int(g) not in over.get(f, {})}
    names = [(r, a) for r in json.loads((config.REPO / "data/presentations.json").read_text(encoding="utf-8"))
             if r["year"] == year for a in r.get("authors") or [] if a.get("name_from_master")]
    items, seen = [], set()
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            if _is_index(page):
                break
            for c in page.chars:
                for m in _CID.finditer(c["text"]):
                    k = (G.font_key(c["fontname"]), int(m.group(1)))
                    if k in want and k not in seen:
                        seen.add(k)
                        img = _crop(page, (c["x0"] - 80, c["top"] - 5, c["x1"] + 80, c["bottom"] + 5), mark=c)
                        items.append({"kind": "glyph", "font": k[0], "gid": k[1], "now": want[k]["char"],
                                      "how": want[k]["how"], "votes": want[k].get("votes"),
                                      "vote_top": want[k].get("vote_top"), "page": page.page_number, "img": img})
        for r, a in names:
            page = pdf.pages[r["source_original"]["page"] - 1]
            lines = G.lines(page, lambda c: G.decode_char(c, year))
            hit = next((ln for ln in lines if a["raw_name"].replace("〓", "") [:2] in ln["text"]), None)
            if not hit:
                continue
            row = [c for c in page.chars if abs(c["top"] - hit["top"]) <= 4]
            img = _crop(page, (min(c["x0"] for c in row) - 4, hit["top"] - 5,
                               max(c["x1"] for c in row) + 4, max(c["bottom"] for c in row) + 5))
            items.append({"kind": "name", "id_record": r["id"], "now": a["raw_name"], "master": a["name"],
                          "page": page.page_number, "img": img})
    return items


def main():
    year = int(sys.argv[1])
    items = collect(year)
    d = OUT / str(year)
    d.mkdir(parents=True, exist_ok=True)
    for p in d.glob("*"):
        p.unlink()
    font = _font(40)
    rows = ["no\tkind\tfont\tgid\tnow\thow\tvotes\tvote_top\tmaster\tpage"]
    for s in range(0, len(items), PER_SHEET):
        chunk = items[s:s + PER_SHEET]
        w = max(it["img"].width for it in chunk) + 160
        h = sum(it["img"].height + 20 for it in chunk)
        sheet = Image.new("RGB", (w, h), "white")
        dr = ImageDraw.Draw(sheet)
        y = 0
        for i, it in enumerate(chunk, s + 1):
            dr.text((10, y + it["img"].height // 2 - 20), f"#{i}", fill="red", font=font)
            sheet.paste(it["img"], (150, y))
            y += it["img"].height + 20
            dr.line((0, y - 10, w, y - 10), fill=(200, 200, 200), width=2)
            rows.append("\t".join(str(x) for x in (
                i, it["kind"], it.get("font", ""), it.get("gid", it.get("id_record", "")), it["now"],
                it.get("how", ""), it.get("votes", ""), it.get("vote_top") or "", it.get("master", ""), it["page"])))
        sheet.save(d / f"sheet_{s // PER_SHEET + 1:02d}.png")
    (d / "index.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"{year}：{len(items)} 項 → {d}（{(len(items) + PER_SHEET - 1) // PER_SHEET} 張圖表）")


if __name__ == "__main__":
    main()
