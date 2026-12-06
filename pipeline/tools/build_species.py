"""物種頁的資料：把 data/extra/species/（對照臺灣物種名錄 TaiCOL 的結果）彙整到「種」的層級。

輸入：data/extra/species/taxa.tsv、paper_taxa.tsv（見該資料夾 README.md）
輸出：site/src/data/species.json
  [{id, name, sci, taicol, cls, order, family, endemic, protected, alien, redlist, iucn, ids}]
  - 亞種、變種併入所屬的種（species_taxon_id）
  - endemic："species"（特有種）／"subspecies"（有特有亞種）／null
  - protected：種或其亞種中最高的保育等級（I > II > III）
  - 只收比對狀態為 matched 的；高於種的類群（目、科⋯）不列
  - 排除交叉驗證（data/extra/species/checklist/verify.tsv）判為 conflict 的比對：
    TaiCOL API 當初的比對結果與 TBN、GBIF 的類群都不同，多半是模糊比對對錯（例如 Meles meles → Melo melo）

TaiCOL 資料採 CC BY 4.0，網站頁面需標示：鍾國芳、邵廣昭 臺灣物種名錄 taicol.tw（查詢日期見 README）。
用法：python3 pipeline/tools/build_species.py
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "data" / "extra" / "species"
OUT = REPO / "site" / "src" / "data" / "species.json"
RANK = {"I": 3, "II": 2, "III": 1}

# 臺灣慣用名：TaiCOL 的「種」層級中文名有些是全種通用名（如豹貓），
# 但在臺灣、研討會發表裡習慣用臺灣族群或俗名（如石虎）；也修正缺中文名、簡體字與「台」。
NAME_TW = {
    "t0032116": "石虎",              # 豹貓 Prionailurus bengalensis
    "t0096631": "臺灣黑熊",          # 亞洲黑熊 Ursus thibetanus
    "t0096289": "穿山甲",            # 中華穿山甲 Manis pentadactyla
    "t0096062": "臺灣野兔",          # 華南兔 Lepus sinensis
    "t0077405": "臺灣長鬃山羊",      # 臺灣野山羊 Capricornis swinhoei
    "t0097258": "食蟹獴",            # 棕簑貓 Urva urva
    "t0027888": "鼬獾",              # 鼬貛 Melogale subaurantiaca
    "t0097748": "臺灣無尾葉鼻蝠",    # 無尾葉鼻蝠 Coelops frithii
    "t0028415": "瓶鼻海豚",          # 真瓶鼻海豚 Tursiops truncatus
    "t0031347": "吳郭魚",            # 莫三比克口孵非鯽 Oreochromis mossambicus
    "t0039322": "紅火蟻",            # 入侵紅火蟻 Solenopsis invicta
    "t0029873": "德國蟑螂",          # 德國姬蠊 Blattella germanica
    "t0031740": "美洲蟑螂",          # 美洲家蠊 Periplaneta americana
    "t0105743": "黑腹絨鼠",          # 名錄為簡體「绒」
    "t0101890": "臺灣原始觀音座蓮",  # 台→臺
    "t0052557": "臺灣赤楊",          # 台→臺
    "t0097427": "大紅紋鳳蝶",        # 名錄無中文名 Byasa polyeuctes
    "t0105378": "臺灣角金龜",        # 名錄無中文名 Dicronocephalus wallichii
    "t0098302": "大鳳蝶",            # 名錄無中文名 Papilio agenor
    "t0066158": "福山魚怪",          # 名錄無中文名 Ichthyoxenus fushanensis
    "t0056829": "臺灣石𩼧",          # 名錄正式名；原資料拆寫成「石魚賓」
}

# 同一物種在名錄中有兩個分類單元時併入一頁：舊 id → 併入的 id
# 臺灣的紅嘴黑鵯在 TaiCOL 為特有種 Hypsipetes nigerrima；題目沿用舊學名 H. leucocephalus 的發表一併歸入
MERGE = {"t0097352": "t0085780"}

# 名錄未標外來狀態而預設為原生、但實為外來者（2026-12 人工修正）
ALIEN_FIX = {
    "t0083704": "cultured",     # 南美白蝦 Penaeus vannamei：原產東太平洋，養殖引進
    "t0029873": "naturalized",  # 德國蟑螂 Blattella germanica：隨人類擴散
    "t0039545": "naturalized",  # 埃及斑蚊 Aedes aegypti：原產非洲
    "t0097085": "invasive",     # 大陸畫眉 Garrulax canorus：籠鳥逸出
}


def tsv(p: Path) -> list[dict]:
    return list(csv.DictReader(p.open(encoding="utf-8"), delimiter="\t"))


def main():
    taxa = {r["taxon_id"]: r for r in tsv(SRC / "taxa.tsv")}
    vf = SRC / "checklist" / "verify.tsv"
    wrong = {r["name"] for r in (tsv(vf) if vf.exists() else []) if r["kind"] == "match" and r["verdict"] == "conflict"}
    papers: dict[str, set[str]] = defaultdict(set)
    members: dict[str, set[str]] = defaultdict(set)  # 種 → 對到的亞種、變種
    for r in tsv(SRC / "paper_taxa.tsv"):
        if r["status"] != "matched" or not r.get("species_taxon_id") or r["name_in_source"] in wrong:
            continue
        sp = MERGE.get(r["species_taxon_id"], r["species_taxon_id"])
        if taxa.get(sp, {}).get("rank") != "Species":
            continue
        papers[sp].add(r["id"])
        if r["taxon_id"] not in (sp, r["species_taxon_id"]):
            members[sp].add(r["taxon_id"])
    out = []
    for sp, ids in papers.items():
        t = taxa[sp]
        subs = [taxa[m] for m in members[sp] if m in taxa]
        prot = max([t["protected"], *(s["protected"] for s in subs)], key=lambda x: RANK.get(x, 0))
        endemic = "species" if t["endemic"] == "TRUE" else "subspecies" if any(s["endemic"] == "TRUE" for s in subs) else None
        out.append({
            "id": sp, "name": NAME_TW.get(sp) or t["common_name_c"] or t["accepted_name"], "sci": t["accepted_name"],
            "taicol": t["common_name_c"] if sp in NAME_TW and t["common_name_c"] not in ("", NAME_TW[sp]) else None,
            "cls": t["class"], "order": t["order"], "family": t["family"],
            "endemic": endemic, "protected": prot if prot in RANK else None,
            # 只對到單一亞種時（臺灣黑熊、石虎⋯），另列亞種學名；保育等級多登錄在亞種，IUCN 則是全球「種」的評估
            "sub_sci": subs[0]["accepted_name"] if len(subs) == 1 and subs[0]["accepted_name"].count(" ") >= 2 else None,
            "alien": ALIEN_FIX.get(sp) or t["alien_type"] or None, "redlist": t["redlist_tw"] or None, "iucn": t["iucn"] or None,
            "ids": sorted(ids, reverse=True),
        })
    out.sort(key=lambda d: (-len(d["ids"]), d["name"]))
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(len(out), "種；特有", sum(1 for d in out if d["endemic"] == "species"), "；保育類", sum(1 for d in out if d["protected"]))


if __name__ == "__main__":
    main()
