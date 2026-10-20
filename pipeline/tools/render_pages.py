"""把每篇發表的原稿頁面轉成 AVIF（個資塗白）：python3 pipeline/tools/render_pages.py [年 ...]

只轉還沒有的圖檔；加 --force 全部重轉。轉完後執行 build.py，presentations.json 才會附上 page_images。
塗白紀錄寫在 data/pages/redactions.tsv（圖檔、塗白區域數），供抽查。
"""

from __future__ import annotations

import json
import sys
import warnings
from collections import defaultdict
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pdfplumber  # noqa: E402

from abec import config, pages  # noqa: E402


def main():
    years = {int(a) for a in sys.argv[1:] if a.isdigit()}
    force = "--force" in sys.argv
    cfg = config.load()
    recs = json.loads((config.REPO / "data" / "presentations.json").read_text(encoding="utf-8"))
    refs = pages.page_refs([r for r in recs if not years or r["year"] in years], cfg)
    todo = defaultdict(set)
    year_of = {r["id"]: r["year"] for r in recs}
    for rid, lst in refs.items():
        for path, page, rel in lst:
            if force or not (pages.OUT.parent / rel).exists():
                todo[(year_of[rid], path)].add((page, rel))
    log_path = pages.OUT / "redactions.tsv"
    log = dict(line.split("\t") for line in log_path.read_text(encoding="utf-8").splitlines()) \
        if log_path.exists() else {}
    n = 0
    for (year, path), items in sorted(todo.items(), key=lambda x: (x[0][0], str(x[0][1]))):
        with pdfplumber.open(str(path)) as pdf:
            for page, rel in sorted(items):
                log[rel] = str(pages.render(pdf, page, year, pages.OUT.parent / rel))
                n += 1
        print(f"{year} {path.name}：{len(items)} 頁", flush=True)
        # 每轉完一個檔就寫入塗白紀錄，中斷也不會遺失
        pages.OUT.mkdir(parents=True, exist_ok=True)
        log_path.write_text("".join(f"{k}\t{v}\n" for k, v in sorted(log.items())), encoding="utf-8")
    print(f"共轉 {n} 頁 → {pages.OUT}")


if __name__ == "__main__":
    main()
