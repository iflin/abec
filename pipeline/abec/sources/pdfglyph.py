"""字型對照表壞掉的 PDF（2009、2011、2012）的字形解碼工具。

這幾年的摘要集由 Word 經 PScript5／Distiller 轉出，嵌入的中文字型（標楷體 DFKaiShu、華康、InnMing）
沒有 ToUnicode，文字層抽出來只有字形編號（CID／glyph id）。字形編號與 Big5 的關係：
  - 2009 的 InnMing：CID − 257 ＝ Big5 序號（每個首碼 157 字）。
  - 2011、2012 的標楷體等：常用字（Big5 一級字）區段是「字形編號 − 偏移量 ＝ Big5 序號」，
    但罕用字不照順序，所以另外用 pipeline/tools/learn_cidmap.py 與 OCR 文字逐頁對齊、
    投票學出對照表，存在 sources/cidmaps/<年>.json（可人工審查、修正）。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .. import normalize as N

CIDMAPS = Path(__file__).resolve().parent / "cidmaps"
UNKNOWN = "〓"  # 無法解碼的字形
_CID = re.compile(r"\(cid:(\d+)\)")


def font_key(fontname: str) -> str:
    """去掉子集前綴：「FGLPHN+DFKaiShu-SB-Estd-BF-ETen-B5-H」→「DFKaiShu-SB-Estd-BF-ETen-B5-H」。"""
    return re.sub(r"^[A-Z]{6}\+", "", fontname)


def big5_index_char(i: int) -> str | None:
    if i < 0:
        return None
    lead, t = 0xA1 + i // 157, i % 157
    if lead > 0xF9:
        return None
    trail = 0x40 + t if t < 63 else 0xA1 + t - 63
    try:
        return bytes([lead, trail]).decode("cp950")
    except UnicodeDecodeError:
        return None


def char_index(ch: str) -> int | None:
    try:
        b = ch.encode("cp950")
    except UnicodeEncodeError:
        return None
    if len(b) != 2:
        return None
    t = b[1] - 0x40 if b[1] < 0x7F else b[1] - 0xA1 + 63
    return (b[0] - 0xA1) * 157 + t


@lru_cache(maxsize=None)
def load_map(year: int) -> dict:
    p = CIDMAPS / f"{year}.json"
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {font: {int(g): v["char"] for g, v in glyphs.items()} for font, glyphs in data["fonts"].items()}


def decode_char(c: dict, year: int) -> str:
    """pdfplumber 的字元 → 文字。沒有 CID 的字元原樣（含相容漢字正規化）。"""
    t = c["text"]
    if "(cid:" not in t:
        return t
    fmap = load_map(year).get(font_key(c["fontname"]), {})
    return _CID.sub(lambda m: fmap.get(int(m.group(1)), UNKNOWN), t)


def lines(page, decode, tol: float = 4) -> list[dict]:
    """依 y 座標分行（上標落在 ±tol 內），行內依 x 排序。decode(c) → 文字。

    回傳 [{"text", "fonts": {font_key: 字數}, "size": 最大字級, "top", "x0", "page"}]。"""
    chars = sorted(page.chars, key=lambda c: (c["top"], c["x0"]))
    rows: list[list] = []
    for c in chars:
        if rows and c["top"] - rows[-1][0]["top"] <= tol:
            rows[-1].append(c)
        else:
            rows.append([c])
    out = []
    for row in rows:
        row.sort(key=lambda c: c["x0"])
        text, prev, fonts, size = "", None, {}, 0
        for c in row:
            t = decode(c)
            if prev is not None and t.strip() and not text.endswith(" ") \
                    and c["x0"] - prev["x1"] > 0.3 * c["size"] and re.match(r"[\x21-\x7e]", t) \
                    and re.search(r"[\x21-\x7e]$", text):
                text += " "
            text += t
            if t.strip():
                k = font_key(c["fontname"])
                fonts[k] = fonts.get(k, 0) + 1
                size = max(size, c["size"])
            prev = c
        text = N.fold_compat(text).strip()
        if text:
            out.append({"text": text, "fonts": fonts, "size": round(size, 1), "top": row[0]["top"],
                        "x0": row[0]["x0"], "page": page.page_number})
    return out
