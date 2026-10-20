"""匯入 2026 年資料（2026CABE for AI/output/all_presentations.json）。

P1 只取題目層級欄位；摘要、關鍵字留到 P4（摘要公開授權確認後，並先修正
原解析程式的已知錯誤）。email 屬個資，一律不匯入。
作者字串的格式是「姓名 上標，姓名 上標*; 單位」，分號後為單位。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import normalize as N

TYPE = {"oral": "oral", "poster": "poster"}

_PLACE = re.compile(r"University|Department|Institute|Taiwan|Taipei|Japan|China|Republic|Academia|"
                    r"大學|研究所|學系|中心|博物館|學會|署|處")


def _looks_like_person(name: str) -> bool:
    if _PLACE.search(name):
        return False
    if re.fullmatch(f"[{N.CJK}]{{2,4}}", name):
        return True
    return bool(re.fullmatch(r"[A-Z][A-Za-z'\-]*\.?(?: [A-Z][A-Za-z'\-]*\.?){1,3}", name))


def _split_authors(s: str):
    if not s:
        return "", ""
    head, _, tail = s.partition(";")
    return head, tail.strip()


def load(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for i, d in enumerate(data, start=1):
        changes, flags = [], []
        title, c, f = N.title(d.get("title"))
        changes += c
        flags += f
        a_raw, affil_tail = _split_authors(d.get("authors") or "")
        authors, c, f = N.authors(a_raw)
        changes += c
        flags += [x for x in f if x != "authors_missing"]
        presenter = (d.get("presenter") or "").strip()
        if not authors and presenter:
            authors = [{"name": presenter, "presenter": True}]
            flags.append("authors_from_presenter_only")
        else:
            pk = N.name_key(presenter)
            hit = [a for a in authors if N.name_key(a["name"]) == pk]
            for a in hit:
                a["presenter"] = True
            if presenter and not hit:
                flags.append("presenter_not_in_authors")
        # 原解析程式常把單位、地名當成作者（例如「University」「Taiwan」）。
        # 像人名的比例太低時，改用報告者，並標記待 P4 重新解析。
        if authors and sum(_looks_like_person(a["name"]) for a in authors) / len(authors) < 0.8:
            authors = [{"name": presenter, "presenter": True}] if presenter else []
            flags = [x for x in flags if x != "presenter_not_in_authors"]
            flags.append("authors_need_reparse")
        if "presenter_not_in_authors" in flags:
            if all(N.has_cjk(a["name"]) for a in authors) and N.has_cjk(presenter):
                # 中文報告者卻不在中文作者清單裡：多半是題目文字被誤當作者
                authors = [{"name": presenter, "presenter": True}]
                flags = [x for x in flags if x != "presenter_not_in_authors"] + ["authors_need_reparse"]
            elif N.has_cjk(presenter) and not any(N.has_cjk(a["name"]) for a in authors):
                # 報告者寫中文名、作者列英文名，留待 P6 人名對照
                flags = [x for x in flags if x != "presenter_not_in_authors"] + ["presenter_name_language_differs"]
        affiliation, c = N.affiliation(d.get("affiliation") or "")
        changes += c
        out.append({
            "id": f"2026-{d['id']}",
            "year": 2026,
            "type": TYPE.get(d.get("type"), "unknown"),
            "code": d["id"],
            "session": d.get("area"),
            "session_en": None,
            "session_code": d.get("area_code"),
            "competition": d.get("competition"),
            "award": None,
            "month": 1,
            "day": 25 + int(d["day"]) if d.get("day") else None,
            "duration_min": None,
            "time": d.get("time"),
            "room": d.get("room"),
            "title": title,
            "title_en": None,
            "authors": authors,
            "affiliation": affiliation or None,
            "species": [],
            "abstract": None,
            "raw": {"title": d.get("title"), "authors": d.get("authors"),
                    "presenter": presenter, "affiliation": d.get("affiliation"), "form": d.get("type")},
            "source": {"file": path.name, "row": i},
            "changes": sorted(set(changes)),
            "flags": sorted(set(flags)),
        })
    return out
