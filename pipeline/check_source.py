"""單年檢查：python3 pipeline/check_source.py 2009 [--show N] [--diff]

轉出指定年份的原始檔紀錄，印出篇數、欄位涵蓋率、與既有紀錄的對應結果與樣本。
"""

import json
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
warnings.filterwarnings("ignore")

from abec import config, reparse, sources  # noqa: E402


def main():
    year = int(sys.argv[1])
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 3
    cfg = config.load()
    srcs = sources.module(year).extract(cfg)
    n = len(srcs) or 1
    print(f"{year}: {len(srcs)} 筆")
    for k in ("code", "type", "session", "title", "title_en", "authors", "authors_en", "affiliations",
              "abstract", "abstract_en", "keywords", "keywords_en"):
        print(f"  {k:13s} {sum(1 for s in srcs if s.get(k)) / n * 100:5.1f}%")
    import build
    recs = [r for r in build.base_records(cfg)[0] if r["year"] == year]
    mod = sources.module(year)
    pairs, us, ur = reparse.match(srcs, recs, getattr(mod, "MATCH_BY_CODE", False))
    print(f"  既有 {len(recs)} 筆；對到 {len(pairs)}、只在原始檔 {len(us)}、只在既有 {len(ur)}")
    for s in srcs[:show]:
        print(json.dumps(s, ensure_ascii=False, indent=1)[:2500])
    if "--diff" in sys.argv:
        print("--- 只在原始檔")
        for i in us:
            print("  ", srcs[i].get("code"), srcs[i].get("title"), "|", srcs[i].get("title_en"), "|", srcs[i].get("page"))
        print("--- 只在既有")
        for j in ur:
            print("  ", recs[j]["id"], recs[j].get("code"), recs[j]["title"])
        print("--- 相似對應")
        for i, j, sc, how in pairs:
            if how != "exact" and how != "code":
                print(f"  {sc} {how}: {srcs[i].get('title')} <> {recs[j]['title']}")


if __name__ == "__main__":
    main()
