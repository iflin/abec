"""1995：摘要集照片重做 OCR 並逐頁校對的文字（data/extra/ocr1995/proof/）；校對稿不齊時用 1995_摘要集.docx（當年打字稿，21 篇，全為口頭發表）。

每篇的結構：題目／作者（有時與單位同一行）／單位（0–2 行）／摘要段落。
題目區是一串「短行」，摘要是長段落；以此切篇。
"""

from __future__ import annotations

import re

from .. import config
from . import common as C
from . import proof

YEAR = 1995
ABSTRACT_LEVEL = "ocr"

FILE = "1995_摘要集.docx"
# 摘要集照片（1995圖檔/1995-000NN.JPG）重做 OCR（pipeline/tools/reocr.py）後逐頁對照校對的文字；
# 齊全時取代 Word 檔（Word 檔是當年人工打字，有零星錯字）
PROOF = config.REPO / "data" / "extra" / "ocr1995" / "proof"
_PHOTOS = sorted(int(f.name[2:5]) for f in (PROOF.parent / "v2").glob("p-*.best.txt"))
PROOFREAD = bool(_PHOTOS) and proof.complete(PROOF, _PHOTOS)
CJK = C.CJK


def _lines(paras):
    """段落 → (段落序號, 行文字)；段落內的換行拆開，nbsp 去掉。"""
    out = []
    for i, p in enumerate(paras):
        for ln in p.split("\n"):
            s = ln.replace("\xa0", " ").replace("　", " ").strip()
            out.append((i, s))
    return out


def _is_head(s: str) -> bool:
    return bool(s) and len(s) <= 45 and not s.endswith(("。", "；", "：")) and "，" not in s


_NAME = f"[{CJK}]{{2,4}}[0-9*＊]*"


def _split_author_line(s: str):
    """「巫紅霏*、周蓮香 台灣大學動物學研究所」→ (作者字串, 單位或 None)。"""
    m = re.match(rf"^({_NAME}(?:\s*[、，,]\s*{_NAME})*)\s+([{CJK}].{{4,}})$", s)
    if m:
        return m.group(1), m.group(2)
    return s, None


def _affil_line(s: str) -> str:
    # 「東海大學環境科學研究所1」→「1 東海大學環境科學研究所」
    m = re.match(r"^(.*?)\s*(\d)$", s)
    if m:
        return f"{m.group(2)} {m.group(1)}"
    return s


def extract(cfg) -> list[dict]:
    if PROOFREAD:
        return proof.records(PROOF, lambda n: f"1995圖檔/1995-{n:05d}.JPG", page_of=lambda n: None, type="oral")
    path = C.raw_main(cfg) / "1995" / FILE
    lines = _lines(C.docx_paragraphs(path))
    # 切篇：前一段是摘要（或檔案開頭）後出現的連續短行 → 題目區
    blocks = []  # [(head_lines[(pi, s)], body_lines)]
    cur = None
    in_body = True
    for pi, s in lines:
        if not s:
            continue
        if _is_head(s) and (in_body or cur is None):
            # 新的一篇開始（題目後至少要再有一行短行才算，否則視為摘要內的短段落）
            cur = {"head": [(pi, s)], "body": []}
            blocks.append(cur)
            in_body = False
        elif not in_body and _is_head(s):
            cur["head"].append((pi, s))
        else:
            in_body = True
            cur["body"].append((pi, s))
    # 只有一行題目區的，是摘要裡的短段落：併回上一篇
    merged = []
    for b in blocks:
        if len(b["head"]) < 2 and merged:
            merged[-1]["body"].extend(b["head"] + b["body"])
        else:
            merged.append(b)

    out = []
    for b in merged:
        head = [s for _, s in b["head"]]
        title = C.clean_title(head[0])
        auth_s, aff0 = _split_author_line(head[1])
        affs = ([aff0] if aff0 else []) + head[2:]
        affs = [_affil_line(a) for a in affs if not C.is_pii_line(a)]
        authors = C.split_authors(auth_s)
        # 依段落重組摘要：同一段落內的行接起來，段落之間換行
        paras, last = [], None
        for pi, s in b["body"]:
            if C.is_pii_line(s) and (C.EMAIL.search(s) or len(s) < 120):
                continue
            if pi != last:
                paras.append([])
                last = pi
            paras[-1].append(s)
        abstract = C.clean_abstract("\n".join(C.join_lines(p) for p in paras))
        out.append(C.record(
            type="oral", title=title, authors=authors,
            affiliations=C.split_affiliations(affs), abstract=abstract,
            file=FILE, page=f"¶{b['head'][0][0]}",
        ))
    return out
