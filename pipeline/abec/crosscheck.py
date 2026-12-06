"""把主總表與各年度的原始 xlsx 交叉比對題目。

各年度 xlsx 是當年較接近原始來源的整理檔。兩邊題目「幾乎相同但不完全相同」
的組合，通常就是其中一邊打錯或 OCR 錯字，列入待審清單，由人決定哪邊正確。
這裡只產生比對結果，不自動修改資料。
"""

from __future__ import annotations

import difflib
import re
from pathlib import Path

import openpyxl

from . import normalize as N

# 不是題目清單的檔案（報名、講者名單、帳務…），或已知為重複的副本。
SKIP = re.compile(r"參加者|報名|講者|攤位|帳務|得獎|比賽結果|口頭題目\(可能不完整\)|\(1\)|\(2\)|\.xlsx\(1\)|細議程|上傳清冊|SYMPOSIUM|LISTOF")


def _key(title: str) -> str:
    """比對鍵：去掉標點與空白、轉小寫；「台」「臺」視為同字。"""
    return re.sub(r"[\s\W_]+", "", title or "").lower().replace("台", "臺")


def _find_titles(path: Path) -> list[tuple[str, str, int]]:
    """在檔案中找出含「題目」欄的工作表，回傳 (工作表, 題目, 列號)。"""
    out = []
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception:
        return out
    for ws in wb:
        rows = list(ws.iter_rows(values_only=True, max_row=5000))
        for hi, row in enumerate(rows[:6]):
            cells = [str(c).strip() if c is not None else "" for c in row]
            cols = [i for i, c in enumerate(cells) if c in ("題目", "投稿題目", "中文題目")]
            if cols:
                ci = cols[0]
                for ri, r in enumerate(rows[hi + 1:], start=hi + 2):
                    if ci < len(r) and r[ci] not in (None, ""):
                        out.append((ws.title, str(r[ci]), ri))
                break
    return out


def year_files(roots: list[Path], year: int) -> list[Path]:
    files = []
    for root in roots:
        d = root / str(year)
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*.xlsx")):
            if p.name.startswith("~$") or SKIP.search(p.name):
                continue
            files.append(p)
    return files


def run(records: list[dict], roots: list[Path]) -> tuple[list[dict], dict]:
    by_year: dict[int, list[dict]] = {}
    for r in records:
        by_year.setdefault(r["year"], []).append(r)
    review, summary = [], {}
    for year, recs in sorted(by_year.items()):
        files = year_files(roots, year)
        if not files:
            summary[year] = {"files": [], "note": "沒有年度題目檔可比對"}
            continue
        src = []
        for f in files:
            for sheet, t, row in _find_titles(f):
                nt, _, _ = N.title(t)
                src.append({"file": f.name, "sheet": sheet, "row": row, "title_raw": t, "key": _key(nt)})
        src_keys = {s["key"] for s in src}
        master_keys = {_key(r["title"]): r for r in recs}
        exact = sum(1 for k in master_keys if k in src_keys)
        unmatched_src = [s for s in src if s["key"] not in master_keys]
        near = 0
        missing = 0
        for k, r in master_keys.items():
            if k in src_keys or not k:
                continue
            best, score = None, 0.0
            for s in unmatched_src:
                sc = difflib.SequenceMatcher(None, k, s["key"]).ratio()
                if sc > score:
                    best, score = s, sc
            if best and score >= 0.8:
                near += 1
                review.append({
                    "year": year, "id": r["id"], "kind": "title_differs",
                    "score": round(score, 3), "master_title": r["title"],
                    "source_title": best["title_raw"],
                    "source": f'{best["file"]}#{best["sheet"]}!{best["row"]}',
                })
                r["flags"] = sorted(set(r["flags"]) | {"title_differs_from_year_file"})
            else:
                missing += 1
        summary[year] = {
            "files": [f.name for f in files],
            "master": len(recs), "source_rows": len(src),
            "exact": exact, "near": near, "master_only": missing,
        }
    return review, summary
