"""公開下載用的詮釋資料（CC BY 4.0）。

只含題目、作者、單位、年份等「已公開發表的事實資料」，不含摘要、關鍵字、
原稿頁面圖與內部審查欄位（摘要著作權屬於各作者，只在網站頁面上展示）。
輸出到 data/public/，網站建置時複製到 /download/。
"""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

from .taxa import GROUPS as TAXA
from .topics import TOPICS

TYPE = {"oral": "口頭報告", "poster": "海報", "keynote": "專題演講", "unknown": "形式未定"}

LICENSE = """台灣動物行為暨生態研討會歷屆發表詮釋資料
==========================================

授權：創用 CC 姓名標示 4.0 國際（CC BY 4.0）
https://creativecommons.org/licenses/by/4.0/deed.zh-hant

內容：歷屆研討會發表的題目、作者、單位、年份、發表形式等詮釋資料。
分類群（taxa）依題目、物種欄位中的物種名對照臺灣物種名錄（TaiCOL）判斷，並以 TBN、GBIF 交叉驗證；
找不到物種名時依題目與關鍵字推定。主題（topic）依題目與關鍵字推定。兩者皆為程式判斷，僅供參考。
不含摘要。摘要的著作權屬於各篇作者，僅於網站頁面上展示，請勿整批擷取或再散布。

引用方式：
動物行為暨生態研討會資料庫（{year}）。台灣動物行為暨生態研討會歷屆發表詮釋資料。{url}

資料經過整理與校對，但仍可能有錯誤；每一筆的網頁上可以回報錯誤。
產生日期：{today}
"""

FIELDS = ["id", "year", "type", "code", "session", "title", "title_en", "authors", "affiliation",
          "species", "taxa", "topic", "has_abstract", "url"]


def run(records: list[dict], out_dir: Path, site_url: str) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    base = site_url.rstrip("/")
    rows = []
    for r in records:
        rows.append({
            "id": r["id"],
            "year": r["year"],
            "type": TYPE.get(r["type"], r["type"]),
            "code": r.get("code") or "",
            "session": r.get("session") or "",
            "title": r["title"],
            "title_en": r.get("title_en") or "",
            "authors": "、".join(a["name"] for a in r.get("authors") or []),
            "affiliation": r.get("affiliation") or "",
            "species": "、".join(r.get("species") or []),
            "taxa": "、".join(TAXA.get(t, t) for t in r.get("taxa") or []),
            "topic": TOPICS.get(r.get("topic") or "", ""),
            "has_abstract": bool(r.get("abstract") or r.get("abstract_en")),
            "url": f"{base}/p/{r['id']}/",
        })
    with (out_dir / "abec-presentations.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    (out_dir / "abec-presentations.json").write_text(
        json.dumps({"license": "CC BY 4.0", "source": base + "/", "generated": date.today().isoformat(),
                    "records": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "LICENSE.txt").write_text(
        LICENSE.format(year=date.today().year, url=base + "/", today=date.today().isoformat()), encoding="utf-8")
    return len(rows)
