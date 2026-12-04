"""對照原稿逐頁校對的文字（data/extra/ocr<年>/proof/p-NNN.txt）。

早年掃描摘要集（1995、1998）重做 OCR（pipeline/tools/reocr.py）後，逐頁對照原稿圖校對，
每頁一個檔，欄位明確標出，不再靠版面猜題目、作者、單位：

    # 校對：…（底稿、對照的圖、特殊處理）
    ---
    類型：摘要            ← 摘要／續頁／非摘要（續頁：接在上一頁那篇的摘要後面；非摘要：目錄、議程等，略過）
    題目：台灣獼猴聲音傳訊的初步研究
    英文題目：…          （可省略）
    作者：謝寶森*         （「、」分隔；* 為報告人；名字後的數字為單位編號，如 王小明1*、陳大文2）
    單位：高雄醫學院生物學系   （每個單位一行；有編號時寫「單位：1 臺灣大學動物學系」）
    摘要：
    第一段……
    第二段……

摘要每段一行，照原稿逐字轉錄（不改用字、不修正原稿的錯字；看不清楚的字以〓標示）。
"""

from __future__ import annotations

import re
from pathlib import Path

from . import common as C

FIELDS = ("類型", "題目", "英文題目", "作者", "單位", "摘要")


def read_page(f: Path) -> dict:
    text = f.read_text(encoding="utf-8")
    body = text.split("\n---\n", 1)[1] if "\n---\n" in text else text
    out: dict = {"單位": [], "摘要": []}
    in_abs = False   # 「摘要：」之後到檔尾都是摘要（摘要是最後一個欄位）
    for ln in body.splitlines():
        if in_abs:
            if ln.strip():
                out["摘要"].append(ln.strip())
            continue
        m = re.match(rf"^({'|'.join(FIELDS)})[：:]\s*(.*)$", ln)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if k == "單位":
            if v:
                out["單位"].append(v)
        elif k == "摘要":
            in_abs = True
            if v:
                out["摘要"].append(v)
        else:
            out[k] = v
    out.setdefault("類型", "摘要")
    return out


def pages(d: Path) -> list[tuple[int, dict]]:
    return [(int(f.stem.split("-")[1]), read_page(f)) for f in sorted(d.glob("p-*.txt"))]


def complete(d: Path, pages_expected) -> bool:
    """校對稿齊全（每個應校對的頁都有檔）才採用；校對到一半時仍用舊來源。"""
    return d.exists() and all((d / f"p-{n:03d}.txt").exists() for n in pages_expected)


def records(d: Path, file, page_of=lambda n: n, **common) -> list[dict]:
    """校對稿 → 來源紀錄（C.record）。file 可以是字串或 callable(頁碼)；page_of：檔名頁碼 → 紀錄的 page 欄。
    common 可以是固定值或 callable(頁碼) → 值（例如依頁碼決定 type、session）。"""
    out = []
    for n, p in pages(d):
        kind = p["類型"]
        if kind.startswith("非摘要"):
            continue
        paras = p["摘要"]
        if kind.startswith("續頁"):
            if out:
                out[-1]["_paras"] += paras
            continue
        extra = {k: (v(n) if callable(v) else v) for k, v in common.items()}
        out.append(C.record(
            title=C.clean_title(p.get("題目", "")),
            title_en=C.clean_title(p["英文題目"]) if p.get("英文題目") else None,
            authors=C.split_authors(p["作者"]) if p.get("作者") else [],
            affiliations=C.split_affiliations(p["單位"]),
            file=file(n) if callable(file) else file, page=page_of(n), abstract_proofread=True,
            _paras=list(paras), **extra,
        ))
    for r in out:
        r["abstract"] = C.clean_abstract("\n".join(r.pop("_paras")))
    return out
