"""匯入主總表（所有文章標題-資料清單與總表-20150202.xlsx 的「投稿總表」）。

主總表涵蓋 1993–2018，是題目層級資料的基礎。每一列轉成一筆發表紀錄，
原始值保留在 *_raw 欄位，正規化值放在主欄位。
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import openpyxl

from . import normalize as N

SHEET = "投稿總表"


def _cell(row, idx, name):
    i = idx.get(name)
    if i is None or i >= len(row):
        return None
    v = row[i]
    if isinstance(v, str):
        v = v.strip()
        if v in ("", "-", "--", "NA", "None"):
            return None
    return v


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _day(v):
    """日：可能是 14、'12'、'25-26'、'06-07'。只取得到單一日時回傳整數。"""
    if v is None:
        return None
    s = str(v).strip()
    if re.fullmatch(r"\d+(\.0)?", s):
        return int(float(s))
    return None


def _split_species(v):
    if not v:
        return []
    out = []
    for p in re.split(r"[、,，;；/]", str(v)):
        t, _ = N.text(p)
        if t:
            out.append(t)
    return out


def load(path: Path) -> list[dict]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[SHEET]
    rows = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(rows)]
    idx = {h: i for i, h in enumerate(header) if h}
    seq = defaultdict(int)
    records = []
    for rownum, row in enumerate(rows, start=2):
        year = _int(_cell(row, idx, "年"))
        title_raw = _cell(row, idx, "題目")
        if year is None and title_raw is None:
            continue
        seq[year] += 1
        changes, flags = [], []

        title, c, f = N.title(title_raw)
        changes += c
        flags += f

        group = _cell(row, idx, "組別")
        ptype, f = N.ptype(_cell(row, idx, "發表形式"), group)
        flags += f

        authors_raw = _cell(row, idx, "作者")
        authors, c, f = N.authors(authors_raw)
        changes += c
        flags += f

        presenter_raw = _cell(row, idx, "報告者")
        if presenter_raw:
            plist, _, _ = N.authors(re.sub(r"[(（][^)）]*[)）]", lambda m: "、" + m.group(0)[1:-1], str(presenter_raw)))
            keys = {N.name_key(p["name"]) for p in plist}
            hit = [a for a in authors if N.name_key(a["name"]) in keys]
            for a in hit:
                a["presenter"] = True
            if authors and not hit:
                flags.append("presenter_not_in_authors")

        affil_src = _cell(row, idx, "單位(整理)") or _cell(row, idx, "單位")
        affiliation, c = N.affiliation(affil_src)
        changes += c

        title_en_raw = _cell(row, idx, "題目-英")
        title_en, _ = N.text(title_en_raw, tai=False) if title_en_raw else ("", [])

        if not title and title_en:
            title = title_en
            flags = [f for f in flags if f != "title_missing"]
            changes.append("title_from_english")

        session, _ = N.text(group) if group else ("", [])
        records.append({
            "id": f"{year}-{seq[year]:04d}",
            "year": year,
            "type": ptype,
            "code": str(_cell(row, idx, "編號") or "") or None,
            "session": session or None,
            "session_en": _cell(row, idx, "組別-英"),
            "competition": N.competition(_cell(row, idx, "競賽")),
            "award": _cell(row, idx, "得獎與否"),
            "month": _int(_cell(row, idx, "月")),
            "day": _day(_cell(row, idx, "日")),
            "duration_min": _int(_cell(row, idx, "時間(分)")),
            "title": title,
            "title_en": title_en or None,
            "authors": authors,
            "affiliation": affiliation or None,
            "species": _split_species(_cell(row, idx, "物種")),
            "abstract": None,
            "raw": {
                "title": title_raw,
                "authors": authors_raw,
                "presenter": presenter_raw,
                "affiliation": _cell(row, idx, "單位"),
                "form": _cell(row, idx, "發表形式"),
            },
            "source": {"file": path.name, "sheet": SHEET, "row": rownum,
                       "serial": _cell(row, idx, "流水號")},
            "changes": sorted(set(changes)),
            "flags": sorted(set(flags)),
        })
    return records
