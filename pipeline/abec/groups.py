"""官方議題分組：各屆主辦單位把發表分成哪些組，以及跨年的學科類別。

資料來源（依原始議程人工整理，見 data/extra/groups/categories.md）：
  data/extra/groups/session_fill.tsv     原本缺分組的篇，依議程補上 session
  data/extra/groups/categories.tsv       組名 → 14 個跨年學科類別
  data/extra/groups/groups_by_year.tsv   各屆官方分組清單（level=topic 學科分組、session 場次）

輸出：
  每篇加上 group（跨年學科類別；對不到時為 None）
  data/groups.json：各屆的學科分組（名稱、類別、篇數）與各類別篇數
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

# 組名對不到對照表時的關鍵詞規則（依序比對，與 categories.md 的歸類原則一致）
KEYWORDS: list[tuple[str, str]] = [
    (r"專題演講|演講|Keynote|開幕|閉幕", "專題演講"),
    (r"林務局|林保署|特生|專區|國家公園|成果|學會|研究站", "機關／學會專場與成果發表"),
    (r"行為", "行為生態"),
    (r"分子|族群遺傳", "分子生態與族群遺傳"),
    (r"分類|親緣|親源|系統|演化|古生物", "系統分類與親緣地理"),
    (r"生理|形態|形態|功能", "生理生態與形態功能"),
    (r"交互|植物", "動植物交互作用與植物生態"),
    (r"保育|經營|管理|入侵|瀕危|濕地|溼地", "保育與經營管理"),
    (r"全球變遷|氣候|生態系|理論|數理|聲景|都市|巨觀", "全球變遷、生態系與理論生態"),
    (r"調查|普查|公民|多樣性|長期|相機|大百科", "生物多樣性調查與公民科學"),
    (r"教育|產業|社會|民俗|跨界", "教育、產業與社會"),
    (r"哺乳|蝙蝠|鳥|魚|兩棲|爬行|昆蟲|甲殼|水域", "類群專題"),
    (r"族群|群聚|生活史|生態|環境", "族群與群聚生態"),
]

# 組名更正（依原始議程；主總表的寫法有誤）
SESSION_FIX = {
    (1998, "群聚生態組"): "族群生態組",
    (1997, "兩棲爬行動物"): "兩棲爬行動物保育組",
    (2006, "E（未標示名稱）"): "E 組（議程未列組名）",
}

# 不算入「學科分組數」的類別
NON_TOPIC = {"機關／學會專場與成果發表", "專題演講", "未分學科／綜合"}


def _tsv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _years(spec: str) -> set[int] | None:
    """「2006」「2007,2008」「2003–2026（16 屆）」→ 年份集合；範圍則回傳 None 以外的區間集合"""
    spec = re.sub(r"（.*?）", "", spec).strip()
    out: set[int] = set()
    for part in spec.split(","):
        m = re.match(r"(\d{4})\s*[–-]\s*(\d{4})", part)
        if m:
            out.update(range(int(m.group(1)), int(m.group(2)) + 1))
        elif part.strip().isdigit():
            out.add(int(part))
    return out


def run(records: list[dict], data_dir: Path) -> tuple[dict, dict]:
    extra = data_dir / "extra" / "groups"
    for p in records:
        fix = SESSION_FIX.get((p["year"], p.get("session")))
        if fix:
            p["session"] = fix
    fill = {r["id"]: r["session"] for r in _tsv(extra / "session_fill.tsv")}
    filled = 0
    for p in records:
        if not p.get("session") and p["id"] in fill:
            p["session"] = fill[p["id"]]
            filled += 1

    cats: dict[str, list[tuple[set[int], str]]] = defaultdict(list)
    for r in _tsv(extra / "categories.tsv"):
        cats[r["name_original"]].append((_years(r["year_range"]), r["category"]))

    # 各屆「組別代碼 → 類別」（2021 的 session 只有 O-A、P-J 這類代碼）
    code_cat: dict[tuple[int, str], str] = {}
    for r in _tsv(extra / "groups_by_year.tsv"):
        if r["level"] == "topic" and r["code"].strip():
            for ys, c in cats.get(r["name"], []):
                if not ys or int(r["year"]) in ys:
                    code_cat.setdefault((int(r["year"]), r["code"].strip()), c)

    def lookup(name: str, year: int) -> str | None:
        for ys, c in cats.get(name, []):
            if not ys or year in ys:
                return c
        return None

    def category(name: str | None, year: int) -> str | None:
        if not name:
            return None
        if c := lookup(name, year):
            return c
        # 「壁報展示競賽／J. 行為生態學」→「行為生態學」，並記下代碼 J
        tail = name.split("／")[-1].strip()
        m = re.match(r"^([A-Z]{1,2})[.．、\s]\s*(.+)$", tail)
        code, bare = (m.group(1), m.group(2)) if m else (None, tail)
        if c := lookup(bare, year) or lookup(tail, year):
            return c
        m2 = re.match(r"^[OP]-([A-Z])$", name)  # 2021：O-A／P-A
        if m2:
            code = m2.group(1)
        if code and (c := code_cat.get((year, code))):
            return c
        for pat, c in KEYWORDS:
            if re.search(pat, bare):
                return c
        return None

    mapped = 0
    for p in records:
        p["group"] = category(p.get("session"), p["year"])
        mapped += p["group"] is not None

    # 各屆的學科分組：優先用 level=topic；沒有學科分組的年份記為「未分組」
    rows = _tsv(extra / "groups_by_year.tsv")
    by_year: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        if r["level"] != "topic":
            continue
        y = int(r["year"])
        c = category(r["name"], y)
        cnt = int(r["count"]) if r["count"].strip().isdigit() else None
        # 同一組分口頭、海報兩列時合併
        hit = next((g for g in by_year[y] if g["name"] == r["name"]), None)
        if hit:
            hit["count"] = (hit["count"] or 0) + (cnt or 0) if (hit["count"] is not None or cnt is not None) else None
            hit["forms"].append(r["form"])
        else:
            by_year[y].append({"code": r["code"], "name": r["name"], "category": c, "count": cnt, "forms": [r["form"]]})
    years = sorted({p["year"] for p in records})
    per_cat: dict[int, Counter] = {y: Counter() for y in years}
    for p in records:
        if p["group"]:
            per_cat[p["year"]][p["group"]] += 1
    out = {
        "non_topic": sorted(NON_TOPIC),
        "years": [
            {
                "year": y,
                "groups": by_year.get(y, []),
                "topic_groups": sum(1 for g in by_year.get(y, []) if g["category"] not in NON_TOPIC),
                "categories": dict(per_cat[y].most_common()),
            }
            for y in years
        ],
    }
    stat = {"filled": filled, "mapped": mapped, "papers": len(records)}
    return out, stat


# ---- 與會人數（data/extra/attendance.tsv，依原始資料人工清點）----
ATTEND_RANK = {"官方宣布人數": 0, "報名名單計數": 1, "與會名單計數": 2, "推估": 3}


def attendance(confs: list[dict], data_dir: Path) -> int:
    """每屆取可信度最高的一筆人數，寫入 conferences 的 attendance 欄位。回傳有人數的屆數。"""
    best: dict[int, dict] = {}
    for r in _tsv(data_dir / "extra" / "attendance.tsv"):
        y = int(r["year"])
        if not r["count"].strip().isdigit():
            continue
        cand = {"count": int(r["count"]), "kind": r["kind"], "note": r["detail"]}
        cur = best.get(y)
        if cur is None or ATTEND_RANK.get(cand["kind"], 9) < ATTEND_RANK.get(cur["kind"], 9):
            best[y] = cand
    for c in confs:
        a = best.get(c["year"])
        if a:
            a["approx"] = a["kind"] in ("推估", "與會名單計數") or "估" in a["note"]
            a["planned"] = "事前預估" in a["note"]
            a["lower"] = any(k in a["note"] for k in ("下限", "不含", "缺", "實際可能略多", "實際更多"))
        c["attendance"] = a
    return len(best)


# ---- 得獎（data/extra/awards_<年>.tsv，依原始得獎名單整理）----
def awards(records: list[dict], data_dir: Path) -> int:
    by_id = {r["id"]: r for r in records}
    n = 0
    for f in sorted((data_dir / "extra").glob("awards_*.tsv")):
        for row in _tsv(f):
            r = by_id.get(row["id"])
            if r and row.get("award"):
                r["award"] = f"{row.get('competition') or ''}{row['award']}"
                n += 1
    return n
