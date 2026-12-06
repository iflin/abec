"""把臺灣物種名錄 TaiCOL 的「物種檔案」整理成「中文名 → 分類群」對照表，供 pipeline/abec/taxa.py 判斷研究對象。

輸入：data/extra/species/checklist/taicol_<日期>/TaiCOL_taxon_<日期>.zip（taicol.tw/zh-hant/download 的「物種檔案」）
輸出：data/extra/species/checklist/names.tsv
  name        中文名（「台」統一為「臺」）
  off         以此為 TaiCOL 正式中文名（common_name_c）的分類群，逗號分隔
  alt         只以此為別名（alternative_name_c）的分類群，逗號分隔
  taxa        代表的分類單元（最多 3 個）：taxon_id|學名|分類群，分號分隔

收錄範圍
  - 種、亞種、變種、型：正式名與別名，2 字以上。
  - 屬以上（科、目、綱⋯）：去掉字尾的「科／屬／目／綱／門／族」（含亞、總、下、次）後 3 字以上，
    例如「果實蠅科」→「果實蠅」、「金龜子科」→「金龜子」。2 字的類群名（「蝙蝠」「珊瑚」）交給 taxa.py 的類群詞。

分類群對應（與網站的九類相同）
  植物界 → 植物；動物界依綱：鳥綱 → 鳥類、哺乳綱 → 哺乳類、爬蟲綱 → 爬行類、兩生綱 → 兩棲類、
  輻鰭魚綱／軟骨魚類／盲鰻／七鰓鰻／肉鰭魚 → 魚類、昆蟲綱 → 昆蟲、其餘動物（含彈尾綱、海鞘、文昌魚）→ 其他無脊椎動物；
  藻類性質的色藻界（褐藻、矽藻、甲藻等）→ 植物；真菌、細菌、原生動物、病毒等 → 微生物。

用法：python3 pipeline/tools/build_taxa_names.py [TaiCOL_taxon_*.zip]
"""

from __future__ import annotations

import csv
import io
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DIR = REPO / "data" / "extra" / "species" / "checklist"
OUT = DIR / "names.tsv"

FISH = {"Actinopteri", "Elasmobranchii", "Holocephali", "Myxini", "Petromyzonti", "Sarcopterygii", "Cladistia"}
# 色藻界中屬於藻類的門（褐藻、黃藻等 Ochrophyta、矽藻、定鞭藻、隱藻、甲藻所在的 Miozoa）
ALGAE = {"Ochrophyta", "Bacillariophyta", "Haptophyta", "Cryptista", "Miozoa"}
SPECIES_RANKS = {"Species", "Subspecies", "Variety", "Form", "Special Form"}
SUFFIX = re.compile(r"(亞|總|下|次)?(科|屬|目|綱|門|族|界)$")


def group(x: dict) -> str | None:
    k, ph, c = x["kingdom"], x["phylum"], x["class"]
    if k == "Plantae":
        return "plant"
    if k == "Animalia":
        if c == "Aves":
            return "bird"
        if c == "Mammalia":
            return "mammal"
        if c == "Reptilia":
            return "reptile"
        if c == "Amphibia":
            return "amphibian"
        if c in FISH:
            return "fish"
        if c == "Insecta":
            return "insect"
        if ph == "Chordata" and not c:
            return None  # 脊索動物門本身等高階類群，無法對到單一類
        return "invertebrate"
    if k == "Chromista":
        return "plant" if ph in ALGAE else "other"
    return "other" if k else None


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else max(DIR.glob("taicol_*/TaiCOL_taxon_*.zip"))
    with zipfile.ZipFile(src) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        rows = list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig")))
    names: dict[str, dict] = defaultdict(lambda: {"off": set(), "alt": set(), "taxa": []})
    for x in rows:
        g = group(x)
        if not g:
            continue
        cands = [(True, x["common_name_c"])] + [(False, a) for a in re.split(r"[,;、]", x["alternative_name_c"] or "")]
        for official, n in cands:
            n = (n or "").strip().replace("台", "臺")
            if not n:
                continue
            if x["rank"] in SPECIES_RANKS:
                if len(n) < 2:
                    continue
            else:
                n = SUFFIX.sub("", n)
                if len(n) < 3:
                    continue
            e = names[n]
            e["off" if official else "alt"].add(g)
            if len(e["taxa"]) < 3:
                e["taxa"].append(f'{x["taxon_id"]}|{x["simple_name"]}|{g}')
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["name", "off", "alt", "taxa"])
        for n in sorted(names):
            e = names[n]
            w.writerow([n, ",".join(sorted(e["off"])), ",".join(sorted(e["alt"] - e["off"])), ";".join(e["taxa"])])
    print(f"{src.name}：{len(rows)} 筆 → {len(names)} 個中文名 → {OUT}")


if __name__ == "__main__":
    main()
