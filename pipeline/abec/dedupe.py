"""同一屆內的重複紀錄。

- 題目相同、作者相同、發表形式相同（或其中一筆形式未知）：視為重複登錄
  （例如 2018 年同一篇重複報名），只保留第一筆，其餘記在 merged_ids。
- 題目相同，但作者或形式不同：可能是同一篇同時列在口頭與海報，或兩篇不同研究，
  不自動合併，只加標記並列入待審清單。
"""

from __future__ import annotations

import re
from collections import defaultdict

from . import normalize as N


def _tkey(t: str) -> str:
    # 「台」「臺」視為同字（題目依原文保留兩種寫法）
    return re.sub(r"[\s\W_]+", "", t or "").lower().replace("台", "臺")


def _akey(r: dict) -> tuple:
    return tuple(sorted(N.name_key(a["name"]) for a in r["authors"]))


def run(records: list[dict]) -> tuple[list[dict], list[dict]]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in records:
        k = _tkey(r["title"])
        if k:
            groups[(r["year"], k)].append(r)
    drop, review = set(), []
    for (year, _), rs in groups.items():
        if len(rs) < 2:
            continue
        keep = rs[0]
        for r in rs[1:]:
            same_authors = _akey(r) == _akey(keep) or not r["authors"]
            types = {keep["type"], r["type"]} - {"unknown"}
            if same_authors and len(types) <= 1:
                drop.add(r["id"])
                keep.setdefault("merged_ids", []).append(r["id"])
                if keep["type"] == "unknown" and r["type"] != "unknown":
                    keep["type"] = r["type"]
                review.append({"year": year, "kind": "merged_duplicate",
                               "kept": keep["id"], "dropped": r["id"], "title": keep["title"]})
            else:
                for x in (keep, r):
                    x["flags"] = sorted(set(x["flags"]) | {"same_title_in_year"})
                review.append({"year": year, "kind": "same_title_not_merged",
                               "kept": keep["id"], "dropped": "", "other": r["id"],
                               "title": keep["title"],
                               "detail": f'{keep["type"]}/{r["type"]}；作者'
                                         f'{"相同" if same_authors else "不同"}'})
    return [r for r in records if r["id"] not in drop], review
