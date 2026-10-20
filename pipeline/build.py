"""P1 資料建置：python3 pipeline/build.py

產出：
  data/presentations.json   全部發表（題目層級）
  data/conferences.json     屆次資料
  data/QUALITY_REPORT.md    品質報告
  data/review/*.csv         待審清單
"""

from __future__ import annotations

import csv
import json
import sys
import warnings
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

from abec import conferences, config, corrections, crosscheck, dedupe, master, y2026  # noqa: E402

FLAG_LABELS = {
    "type_from_registration_form": "發表形式只有報名意願（2018）",
    "presenter_not_in_authors": "報告者不在作者清單中",
    "presenter_name_language_differs": "報告者與作者中英文名不同",
    "title_differs_from_year_file": "題目與年度題目檔不一致",
    "same_title_in_year": "同屆有相同題目（未合併）",
    "binomial_glued": "學名疑似少了空白",
    "title_truncated": "題目疑似被截斷",
    "title_missing": "缺題目",
    "lost_char": "題目有遺失字（?）",
    "simplified_char": "題目疑似含簡體字",
    "author_lost_char": "作者姓名有遺失字（?）",
    "author_bopomofo": "作者姓名含注音符號",
    "author_suspicious_length": "作者姓名長度異常",
    "authors_missing": "缺作者",
    "authors_need_reparse": "作者需重新解析（2026）",
    "authors_from_presenter_only": "只有報告者、無完整作者（2026）",
}
CHANGE_LABELS = {
    "punct": "標點統一（全形／半形）",
    "tai": "「台」→「臺」",
    "compat_char": "相容漢字轉標準字",
    "variant_char": "異體字統一",
    "affil_prefix": "單位去除「國立／私立／臺灣省」",
    "repeat_removed": "移除重複的題目片段",
    "correction": "套用人工修正",
    "author_space_split": "以空白分隔的作者拆開",
    "author_marks_removed": "移除作者姓名上的編號與星號",
    "author_surname_pairs_joined": "英文姓、名合併",
    "title_from_english": "中文題目空白，改用英文題目",
}


def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys or ["empty"])
        w.writeheader()
        w.writerows(rows)


def pct(a, b):
    return f"{a / b * 100:.0f}%" if b else "—"


def report(recs, confs, xsum, xrev, duprev, unused) -> str:
    years = sorted({r["year"] for r in recs})
    exp = {c["year"]: c.get("expected_counts") for c in confs}
    L = ["# 資料品質報告（P1：題目層級）", "",
         "由 `pipeline/build.py` 自動產生，請勿手動編輯。", "",
         f"- 發表總數：**{len(recs):,}** 筆（{years[0]}–{years[-1]}，共 {len(years)} 屆有資料）",
         f"- 屆次資料：{len(confs)} 屆",
         f"- 待審清單：題目不一致 {len(xrev)} 筆、重複紀錄 {len(duprev)} 組", "",
         "## 各屆概況", "",
         "| 年 | 筆數 | 舊統計總數 | 口頭 | 海報 | 專題 | 形式未定 | 有作者 | 有單位 | 有物種 | 有英文題目 | 待審標記 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for y in years:
        rs = [r for r in recs if r["year"] == y]
        t = Counter(r["type"] for r in rs)
        e = (exp.get(y) or {}).get("total")
        flagged = sum(1 for r in rs if r["flags"])
        L.append(f"| {y} | {len(rs)} | {e if e is not None else '—'} | {t['oral']} | {t['poster']} | "
                 f"{t['keynote']} | {t['unknown']} | {pct(sum(1 for r in rs if r['authors']), len(rs))} | "
                 f"{pct(sum(1 for r in rs if r['affiliation']), len(rs))} | "
                 f"{pct(sum(1 for r in rs if r['species']), len(rs))} | "
                 f"{pct(sum(1 for r in rs if r['title_en']), len(rs))} | {flagged} |")
    L += ["", "「舊統計總數」來自主總表的「各屆投稿篇數」工作表，與實際筆數不同的年份需要追查。", "",
          "## 自動修正", "", "| 修正 | 筆數 |", "|---|---|"]
    for k, n in Counter(c for r in recs for c in r["changes"]).most_common():
        L.append(f"| {CHANGE_LABELS.get(k, k)} | {n} |")
    L += ["", "## 待審標記", "", "| 標記 | 筆數 |", "|---|---|"]
    for k, n in Counter(f for r in recs for f in r["flags"]).most_common():
        L.append(f"| {FLAG_LABELS.get(k, k)} | {n} |")
    L += ["", "明細見 `data/review/flags.csv`。", "",
          "## 與年度題目檔交叉比對", "",
          "| 年 | 年度檔筆數 | 完全一致 | 幾乎一致（待審） | 只在主總表 |", "|---|---|---|---|---|"]
    for y, s in sorted(xsum.items()):
        if "note" in s:
            L.append(f"| {y} | {s['note']} | | | |")
        else:
            L.append(f"| {y} | {s['source_rows']} | {s['exact']} | {s['near']} | {s['master_only']} |")
    L += ["", "「幾乎一致」的組合明細見 `data/review/title_crosscheck.csv`：通常是其中一邊有錯字，"
          "確認後寫入 `corrections/titles.yaml`。", ""]
    if unused:
        L += ["## 未套用的人工修正", ""]
        for u in unused:
            L.append(f"- {u.get('id', '全域')}：{u['from']} → {u['to']}")
        L.append("")
    n2018 = sum(1 for r in recs if r["year"] == 2018 and r["type"] == "unknown")
    L += ["## 已知限制", "",
          f"- 2018 年主總表只有題目與作者，沒有單位；{n2018} 筆的發表形式只有報名意願，需以 2018 議程確認。",
          "- 2019–2025 年（2021 除外）尚無資料；2021 年將在 P4 從摘要 PDF 解析。",
          "- 2026 年作者欄位來自原解析程式，部分錯誤，P4 重新解析。",
          "- 人名尚未合併（同一人的不同寫法、中英文名），在 P6 處理。", ""]
    return "\n".join(L)


def main():
    cfg = config.load()
    raw = config.path(cfg["sources"]["raw_main"])
    extra = config.path(cfg["sources"]["raw_extra"])
    out = config.path(cfg["output"]["dir"])
    review_dir = config.path(cfg["output"]["review_dir"])

    recs = master.load(raw / cfg["files"]["master"])
    xrev, xsum = crosscheck.run(recs, [raw, extra])
    unused = corrections.apply(recs, config.REPO / "corrections" / "titles.yaml")
    recs, duprev = dedupe.run(recs)
    recs += y2026.load(config.path(cfg["sources"]["y2026"]) / cfg["files"]["y2026_json"])
    confs = conferences.load(raw / cfg["files"]["master"], raw / cfg["files"]["venues"],
                             raw / cfg["files"]["dates"], config.path(cfg["files"]["legacy_map"]))

    out.mkdir(parents=True, exist_ok=True)
    (out / "presentations.json").write_text(
        json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "conferences.json").write_text(
        json.dumps(confs, ensure_ascii=False, indent=1), encoding="utf-8")
    write_csv(review_dir / "title_crosscheck.csv", xrev)
    write_csv(review_dir / "duplicates.csv", duprev)
    write_csv(review_dir / "flags.csv", [
        {"id": r["id"], "year": r["year"], "flags": "、".join(FLAG_LABELS.get(f, f) for f in r["flags"]),
         "title": r["title"], "authors_raw": r["raw"]["authors"], "presenter_raw": r["raw"]["presenter"]}
        for r in recs if r["flags"]])
    (out / "QUALITY_REPORT.md").write_text(report(recs, confs, xsum, xrev, duprev, unused), encoding="utf-8")
    print(f"發表 {len(recs)} 筆、屆次 {len(confs)} 屆；待審：題目 {len(xrev)}、重複 {len(duprev)}；"
          f"未套用修正 {len(unused)}")


if __name__ == "__main__":
    main()
