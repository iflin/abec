"""物種頁的資料：把 data/extra/species/（對照臺灣物種名錄 TaiCOL 的結果）彙整到「種」的層級。

輸入：data/extra/species/taxa.tsv、paper_taxa.tsv（見該資料夾 README.md）
輸出：site/src/data/species.json
  [{id, name, sci, cls, order, family, endemic, protected, alien, redlist, iucn, ids}]
  - 亞種、變種併入所屬的種（species_taxon_id）
  - endemic："species"（特有種）／"subspecies"（有特有亞種）／null
  - protected：種或其亞種中最高的保育等級（I > II > III）
  - 只收比對狀態為 matched 的；高於種的類群（目、科⋯）不列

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


def tsv(p: Path) -> list[dict]:
    return list(csv.DictReader(p.open(encoding="utf-8"), delimiter="\t"))


def main():
    taxa = {r["taxon_id"]: r for r in tsv(SRC / "taxa.tsv")}
    papers: dict[str, set[str]] = defaultdict(set)
    members: dict[str, set[str]] = defaultdict(set)  # 種 → 對到的亞種、變種
    for r in tsv(SRC / "paper_taxa.tsv"):
        if r["status"] != "matched" or not r.get("species_taxon_id"):
            continue
        sp = r["species_taxon_id"]
        if taxa.get(sp, {}).get("rank") != "Species":
            continue
        papers[sp].add(r["id"])
        if r["taxon_id"] != sp:
            members[sp].add(r["taxon_id"])
    out = []
    for sp, ids in papers.items():
        t = taxa[sp]
        subs = [taxa[m] for m in members[sp] if m in taxa]
        prot = max([t["protected"], *(s["protected"] for s in subs)], key=lambda x: RANK.get(x, 0))
        endemic = "species" if t["endemic"] == "TRUE" else "subspecies" if any(s["endemic"] == "TRUE" for s in subs) else None
        out.append({
            "id": sp, "name": t["common_name_c"] or t["accepted_name"], "sci": t["accepted_name"],
            "cls": t["class"], "order": t["order"], "family": t["family"],
            "endemic": endemic, "protected": prot if prot in RANK else None,
            "alien": t["alien_type"] or None, "redlist": t["redlist_tw"] or None, "iucn": t["iucn"] or None,
            "ids": sorted(ids, reverse=True),
        })
    out.sort(key=lambda d: (-len(d["ids"]), d["name"]))
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(len(out), "種；特有", sum(1 for d in out if d["endemic"] == "species"), "；保育類", sum(1 for d in out if d["protected"]))


if __name__ == "__main__":
    main()
