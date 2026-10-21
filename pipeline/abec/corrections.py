"""套用 corrections/*.yaml 的人工修正。"""

from __future__ import annotations

from pathlib import Path

import yaml

FIELDS = ("title", "title_en", "affiliation")


def apply(records: list[dict], path: Path) -> list[dict]:
    """回傳未能套用的條目（品質報告會列出）。"""
    if not path.exists():
        return []
    spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    unused = []
    for g in spec.get("global") or []:
        hits = 0
        for r in records:
            for f in FIELDS:
                v = r.get(f)
                if v and g["from"] in v:
                    r[f] = v.replace(g["from"], g["to"])
                    r["changes"] = sorted(set(r["changes"]) | {"correction"})
                    hits += 1
        if not hits:
            unused.append({"kind": "global", **g})
    by_id = {r["id"]: r for r in records}
    for c in spec.get("records") or []:
        r = by_id.get(c["id"])
        v = r.get(c["field"]) if r else None
        if not v or c["from"] not in v:
            unused.append({"kind": "record", **c})
            continue
        r[c["field"]] = v.replace(c["from"], c["to"])
        r["changes"] = sorted(set(r["changes"]) | {"correction"})
        r["flags"] = [f for f in r["flags"] if f != "title_differs_from_year_file"]
    return unused


def apply_authors(records: list[dict], path: Path) -> int:
    """corrections/authors.tsv：作者姓名的整體替換（from → to，完全相同才替換）。回傳替換次數。"""
    if not path.exists():
        return 0
    rows = [ln.split("\t") for ln in path.read_text(encoding="utf-8").splitlines()[1:] if ln.strip()]
    fix = {r[0]: r[1] for r in rows if len(r) >= 2}
    n = 0
    for r in records:
        for key in ("authors", "authors_en"):
            for a in r.get(key) or []:
                if a.get("name") in fix:
                    a["name"] = fix[a["name"]]
                    r["changes"] = sorted(set(r.get("changes") or []) | {"correction"})
                    n += 1
    return n
