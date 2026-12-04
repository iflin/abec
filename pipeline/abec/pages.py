"""原稿頁面圖：每篇發表對應到原始 PDF 的頁面，轉成 AVIF 圖檔（個資塗白）。

  - page_refs()：每篇對應的頁面（同一檔案中，從本篇起始頁到下一篇起始頁的前一頁，最多 3 頁）
  - render()：轉圖；email、電話、通訊作者／地址行先以文字層定位後塗白
圖檔放在 data/pages/<年>/<檔案代號>-p<頁>.avif（不進 git），presentations.json 的
page_images 記相對於 data/ 的路徑。build.py 只附上已存在的圖檔；轉圖用 pipeline/tools/render_pages.py。
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from pathlib import Path

from . import config
from .sources import common as C

DPI = 150
QUALITY = 60
MAX_PAGES = 3
OUT = config.REPO / "data" / "pages"

_ADDR = re.compile(r"\d+\s*號|[路街]\S{0,6}\d+|\bNo\.\s*\d+|\bSec\.\s*\d|\bTel\b|\bFax\b|郵遞|信箱")
_PLACE = re.compile(r"[市縣鄉鎮區]|Rd\.|Road|Street|St\.|Dist")
_MAILISH = re.compile(r"(?i)\w\.(?:edu|com|gov|org|net)\b|\.tw\b")  # OCR 把 @ 認錯時仍要塗白


def publishable(data_dir: Path) -> set[str]:
    """可以公開的原稿頁面圖（相對 data/ 的路徑）。

    必須在 pages/redactions.tsv（或早年 OCR 頁的 pages/<年>/ocr-redactions.tsv）有塗白紀錄；沒有文字層的頁（塗白數 -1）無法自動找出聯絡資訊，
    要人工看過、列進 pages/reviewed.tsv（每行一個路徑，# 開頭為註解）才算。
    """
    red = data_dir / "pages" / "redactions.tsv"
    rev = data_dir / "pages" / "reviewed.tsv"
    reviewed = {ln.split("\t")[0].strip() for ln in rev.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.startswith("#")} if rev.exists() else set()
    out = set()
    if red.exists():
        for ln in red.read_text(encoding="utf-8").splitlines():
            rel, _, n = ln.partition("\t")
            if rel and (n.strip() != "-1" or rel in reviewed):
                out.add(rel)
    # 早年摘要集的 OCR 頁（pipeline/tools/ocr_abstracts.py 轉出 pages/<年>/ocr-p<頁>.avif）：
    # 依 OCR 行框塗白，紀錄在 pages/<年>/ocr-redactions.tsv（檔名、塗白數）
    for f in (data_dir / "pages").glob("*/ocr-redactions.tsv"):
        for ln in f.read_text(encoding="utf-8").splitlines():
            name, _, n = ln.partition("\t")
            rel = f"pages/{f.parent.name}/{name}"
            if name and (n.strip() != "-1" or rel in reviewed):
                out.add(rel)
    return out


THUMB_W = 240  # 單篇頁「原稿」小卡顯示約 120px 寬，兩倍解析度
THUMB_QUALITY = 50


def thumb_path(src: Path) -> Path:
    """原稿頁面圖的縮圖：同一資料夾，<檔名>.thumb.avif。"""
    return src.with_name(src.name.removesuffix(".avif") + ".thumb.avif")


def is_thumb(rel: str) -> bool:
    return rel.endswith(".thumb.avif")


def source_of(rel: str) -> str:
    """縮圖對應的原圖相對路徑（不是縮圖就原樣傳回）；縮圖能不能公開跟著原圖。"""
    return rel.removesuffix(".thumb.avif") + ".avif" if is_thumb(rel) else rel


def make_thumb(src: Path, im=None) -> Path:
    """由（已塗白的）原稿頁面圖產生縮圖；im 可傳入已開啟的圖，省一次解碼。"""
    from PIL import Image

    im = (im if im is not None else Image.open(src)).convert("L")
    w, h = im.size
    t = im.resize((THUMB_W, round(h * THUMB_W / w)), Image.LANCZOS)
    dest = thumb_path(src)
    t.save(dest, "AVIF", quality=THUMB_QUALITY)
    return dest


def pdf_index(cfg) -> dict[tuple[int, str], Path]:
    """(年, 檔名) → 原始 PDF 路徑。"""
    idx = {}
    roots = [config.path(cfg["sources"]["raw_main"]), config.path(cfg["sources"]["raw_extra"]),
             config.path(cfg["sources"]["web"])]  # 網路資料/<年>/：2019–2024 的摘要集與大會手冊
    for root in roots:
        for d in root.iterdir():
            if d.is_dir() and d.name.isdigit():
                for p in d.rglob("*.pdf"):
                    idx.setdefault((int(d.name), p.name), p)
    for p in config.path(cfg["sources"]["y2026"]).glob("*.pdf"):
        idx[(2026, p.name)] = p
    for p in config.path(cfg["sources"]["supplement"]).glob("[0-9][0-9][0-9][0-9]*.pdf"):
        idx[(int(p.name[:4]), p.name)] = p
    return idx


def file_code(name: str) -> str:
    return hashlib.md5(name.encode("utf-8")).hexdigest()[:8]


def image_rel(year: int, name: str, page: int) -> str:
    return f"pages/{year}/{file_code(name)}-p{page:03d}.avif"


def page_refs(recs, cfg) -> dict[str, list[tuple[Path, int, str]]]:
    """紀錄 id → [(PDF 路徑, 頁碼, 圖檔相對路徑)]。"""
    idx = pdf_index(cfg)
    groups = defaultdict(list)
    for r in recs:
        so = r.get("source_original") or {}
        if isinstance(so.get("page"), int) and (so.get("file") or "").endswith(".pdf"):
            groups[(r["year"], so["file"])].append(r)
    out = {}
    for (year, name), rs in groups.items():
        path = idx.get((year, name))
        if not path:
            continue
        starts = sorted({r["source_original"]["page"] for r in rs})
        for r in rs:
            p = r["source_original"]["page"]
            nxt = next((s for s in starts if s > p), None)
            last = min(nxt - 1, p + MAX_PAGES - 1) if nxt else p
            if year == 2020:  # 手冊每頁一篇（開閉幕演講兩頁），各組摘要後面接的是議程頁
                last = p + 1 if r["type"] == "keynote" else p
            out[r["id"]] = [(path, q, image_rel(year, name, q)) for q in range(p, max(p, last) + 1)]
    return out


def _rows(page, decode):
    chars = sorted(page.chars, key=lambda c: (c["top"], c["x0"]))
    rows = []
    for c in chars:
        if rows and c["top"] - rows[-1][0]["top"] <= 3:
            rows[-1].append(c)
        else:
            rows.append([c])
    for row in rows:
        row.sort(key=lambda c: c["x0"])
        yield "".join(decode(c) for c in row), (min(c["x0"] for c in row), min(c["top"] for c in row),
                                                max(c["x1"] for c in row), max(c["bottom"] for c in row))


def pii_boxes(page, decode) -> list[tuple]:
    """需要塗白的區域：含 email、電話、通訊作者／聯絡資訊的行，以及地址行。"""
    boxes = []
    for text, box in _rows(page, decode):
        t = re.sub(r"\s+", " ", text)
        if C.EMAIL.search(t) or C.PHONE.search(t) or C.is_pii_line(t) or "@" in t \
                or (_ADDR.search(t) and _PLACE.search(t) and len(t) < 90):
            boxes.append(box)
    return boxes


def ocr_pii_boxes(year: int, page_no: int, page) -> list[tuple] | None:
    """文字層損毀的頁（2020）：email 找不到文字，改用 OCR 行框定位（data/extra/ocr<年>/p-NNN.vision.tsv）。"""
    f = OUT.parent / "extra" / f"ocr{year}" / f"p-{page_no:03d}.vision.tsv"
    if not f.exists():
        return None
    boxes = []
    for ln in f.read_text(encoding="utf-8").splitlines():
        x, y, w, h, _, t = ln.split("\t", 5)
        if "@" in t or C.EMAIL.search(t) or C.PHONE.search(t) or C.is_pii_line(t) or _MAILISH.search(t):
            x, y, w, h = float(x), float(y), float(w), float(h)
            boxes.append((x * page.width, y * page.height, (x + w) * page.width, (y + h) * page.height))
    return boxes


def decoder(year: int):
    if year == 2009:
        from .sources import y2009
        return y2009._char_text
    if year in (2011, 2012):
        from .sources import pdfglyph as G
        return lambda c: G.decode_char(c, year)
    return lambda c: c["text"]


def render(pdf, page_no: int, year: int, dest: Path) -> int:
    """轉一頁；回傳塗白的區域數（沒有文字層時為 -1）。"""
    from PIL import ImageDraw

    page = pdf.pages[page_no - 1]
    # 文字層損毀的頁只信 OCR：亂碼裡碰巧有「@」會把作者行、內文誤塗白
    ocr_boxes = ocr_pii_boxes(year, page_no, page)
    boxes = ocr_boxes if ocr_boxes is not None else pii_boxes(page, decoder(year))
    im = page.to_image(resolution=DPI).original.convert("L")
    k = DPI / 72
    dr = ImageDraw.Draw(im)
    for x0, top, x1, bottom in boxes:
        dr.rectangle(((x0 - 2) * k, (top - 2) * k, (x1 + 2) * k, (bottom + 2) * k), fill=255)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "AVIF", quality=QUALITY)
    make_thumb(dest, im)
    # 沒有文字層的掃描頁無法自動找出個資，記 -1 以便抽查時辨認（不是「檢查過、沒有個資」）
    return len(boxes) if page.chars or ocr_boxes is not None else -1
