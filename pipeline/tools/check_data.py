"""資料檢查：pipeline 跑完後執行，有錯就以非 0 結束（網站建置前的關卡）。

  python3 pipeline/tools/check_data.py

兩類檢查：
1. 回歸測試：曾經判錯、修正過的類群判斷（2026-12 網站檢查等），確保之後改規則時不會再錯回去。
2. 一致性：各檔案之間的數字要對得起來（研究者、機構、物種的篇數與發表清單一致，id 都存在）。
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

# id → (主要類群, 必須包含的類群, 不可包含的類群)。None 表示不檢查。
TAXA_CASES: dict[str, tuple[str | None, set[str], set[str]]] = {
    "2011-0142": ("invertebrate", {"invertebrate"}, {"fish"}),            # 海洋鰓蛭：「鰓」不是魚
    "2015-0208": ("invertebrate", {"invertebrate"}, {"fish"}),            # 鰓足類
    "2010-0249": ("reptile", {"reptile", "invertebrate"}, {"fish"}),      # 綠蠵龜＋鰓蛭
    "2018-0142": ("bird", {"bird"}, {"mammal"}),                         # 貓頭鷹不是貓
    "2022-N-H-3": ("amphibian", {"amphibian"}, {"mammal"}),              # 牛蛙不是牛
    "2009-0034": ("reptile", {"reptile", "invertebrate"}, set()),        # 鈍頭蛇吃蝸牛：兩類群，不是未標註
    "2022-P-J-6": (None, set(), {"mammal"}),                             # 牛津奈米孔
    "2024-F12G": ("mammal", {"mammal"}, {"invertebrate"}),               # 龍蝦洞是地名
    "2023-EP09": ("invertebrate", {"invertebrate"}, {"mammal", "fish"}), # 海牛亞目是海蛞蝓
    "2024-PC101": ("invertebrate", {"invertebrate"}, {"mammal", "fish"}),
    "2010-0037": ("mammal", {"mammal", "insect"}, set()),                # 蝠蠅：宿主為主要類群
    "2016-0265": ("bird", {"bird"}, {"invertebrate"}),                   # 瘧原蟲不是無脊椎動物
    "2015-0092": ("reptile", {"reptile"}, {"invertebrate"}),             # 血液寄生蟲
    "2026-PD16": ("reptile", {"reptile"}, {"invertebrate"}),
    "2006-0080": ("insect", {"insect"}, {"invertebrate"}),               # 紅紋沫蟬
}


def main() -> int:
    errors: list[str] = []
    P = json.loads((DATA / "presentations.json").read_text(encoding="utf-8"))
    byid = {p["id"]: p for p in P}

    # 1. 回歸測試
    for pid, (primary, must, mustnot) in TAXA_CASES.items():
        p = byid.get(pid)
        if not p:
            errors.append(f"[回歸] 找不到 {pid}")
            continue
        taxa = set(p.get("taxa") or [])
        if primary is not None and p.get("taxa_primary") != primary:
            errors.append(f"[回歸] {pid} 主要類群應為 {primary}，現為 {p.get('taxa_primary')}（{p['title'][:30]}）")
        if must - taxa:
            errors.append(f"[回歸] {pid} 缺少類群 {sorted(must - taxa)}（{p['title'][:30]}）")
        if mustnot & taxa:
            errors.append(f"[回歸] {pid} 不應有類群 {sorted(mustnot & taxa)}（{p['title'][:30]}）")

    # 2. 一致性
    ids = set(byid)
    if len(ids) != len(P):
        errors.append(f"[一致] 發表 id 重複：{[k for k, n in Counter(p['id'] for p in P).items() if n > 1][:5]}")
    for p in P:
        if p.get("taxa_primary") and p["taxa_primary"] not in (p.get("taxa") or []):
            errors.append(f"[一致] {p['id']} 主要類群 {p['taxa_primary']} 不在 taxa 清單裡")

    people = json.loads((DATA / "people.json").read_text(encoding="utf-8"))
    pids = {x["id"] for x in people}
    authored: Counter = Counter()
    for p in P:
        for a in p.get("authors") or []:
            if a.get("name") and a.get("pid") not in pids:
                errors.append(f"[一致] {p['id']} 作者 {a['name']} 的 pid {a.get('pid')} 不在 people.json")
        for pid in {a["pid"] for a in p.get("authors") or [] if a.get("pid")}:
            authored[pid] += 1
    for x in people:
        if x["count"] != len(x["papers"]) or x["count"] != authored[x["id"]]:
            errors.append(f"[一致] 研究者 {x['name']}（{x['id']}）篇數 {x['count']}／清單 {len(x['papers'])}／作者欄 {authored[x['id']]} 不一致")
        if set(x["papers"]) - ids:
            errors.append(f"[一致] 研究者 {x['name']} 有不存在的發表 id")

    insts = json.loads((DATA / "institutions.json").read_text(encoding="utf-8"))
    for x in insts:
        if x["count"] != len(set(x["papers"])) or set(x["papers"]) - ids:
            errors.append(f"[一致] 機構 {x['name']} 篇數與發表清單不一致")

    sp_file = ROOT / "site" / "src" / "data" / "species.json"
    if sp_file.exists():
        for s in json.loads(sp_file.read_text(encoding="utf-8")):
            if set(s["ids"]) - ids:
                errors.append(f"[一致] 物種 {s['name']} 有不存在的發表 id：{sorted(set(s['ids']) - ids)[:3]}")

    confs = json.loads((DATA / "conferences.json").read_text(encoding="utf-8"))
    years = {c["year"] for c in confs}
    for y in sorted({p["year"] for p in P} - years):
        errors.append(f"[一致] {y} 年有發表，但 conferences.json 沒有這一屆")
    for c in confs:
        if c.get("held") is False and any(p["year"] == c["year"] for p in P):
            errors.append(f"[一致] {c['year']} 標為未舉辦，卻有發表")

    if errors:
        print(f"資料檢查失敗（{len(errors)} 項）：")
        for e in errors[:80]:
            print("  " + e)
        return 1
    print(f"資料檢查通過：回歸測試 {len(TAXA_CASES)} 篇、發表 {len(P)}、研究者 {len(people)}、機構 {len(insts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
