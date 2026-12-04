"""讀者錯誤回報（網站單篇頁的「回報錯誤」表單 → Cloudflare D1 資料庫 cabe-reports）。

    python3 pipeline/tools/reports.py              # 列出未處理的回報
    python3 pipeline/tools/reports.py --all        # 全部（含已處理）
    python3 pipeline/tools/reports.py done 3 5     # 標為已更正
    python3 pipeline/tools/reports.py wontfix 4    # 標為不更正（原稿就是如此、誤報、灌水）
    python3 pipeline/tools/reports.py --local      # 讀本機測試資料庫（wrangler pages dev 用的）

需要已登入 wrangler（npx wrangler login）。回報不含任何聯絡方式或 IP。
更正的做法：OCR 摘要改 data/extra/ocr<年>/proof/ 的校對檔；其他欄位用 corrections/ 底下的更正表。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
import subprocess
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
DB = "cabe-reports"
SECTION = {"title": "題目", "authors": "作者", "affiliation": "單位", "abstract": "摘要"}


def sql(command: str, local: bool) -> list[dict]:
    r = subprocess.run(["npx", "wrangler", "d1", "execute", DB, "--local" if local else "--remote", "--json", "--command", command],
                       cwd=SITE, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("wrangler 執行失敗（是否已登入？）：\n" + (r.stderr or r.stdout)[-800:])
    return json.loads(r.stdout)[0]["results"]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    local = "--local" in sys.argv
    if args and args[0] in ("done", "wontfix", "new"):
        ids = [int(x) for x in args[1:]]
        if not ids:
            sys.exit("請給回報編號")
        sql(f"UPDATE reports SET status = '{args[0]}' WHERE id IN ({','.join(map(str, ids))})", local)
        print(f"已標為 {args[0]}：{', '.join(map(str, ids))}")
        return
    where = "" if "--all" in sys.argv else "WHERE status = 'new'"
    rows = sql(f"SELECT * FROM reports {where} ORDER BY id", local)
    if not rows:
        print("沒有未處理的回報" if where else "沒有回報")
        return
    for r in rows:
        t = datetime.fromisoformat(r["created"].replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=8)))
        head = f"#{r['id']}  {t:%Y-%m-%d %H:%M}  {r['paper']}"
        if r["section"]:
            head += f"（{SECTION.get(r['section'], r['section'])}）"
        if r["status"] != "new":
            head += f"  [{r['status']}]"
        print(head)
        print(f"    https://cabe.tw/p/{r['paper']}/")
        if r["original"] or r["correction"]:
            print(f"    {r['original'] or '（未填）'}  →  {r['correction'] or '（未填）'}")
        if r["note"]:
            print(f"    說明：{r['note']}")
        if r["context"]:
            print(f"    前後文：…{r['context']}…")
        print()
    print(f"共 {len(rows)} 筆")


if __name__ == "__main__":
    main()
