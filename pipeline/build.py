"""資料建置：python3 pipeline/build.py

流程：主總表（P1）→ 以原始檔重新轉出的資料更新（P4，pipeline/abec/sources/）。

產出：
  data/presentations.json   全部發表
  data/conferences.json     屆次資料
  data/QUALITY_REPORT.md    品質報告
  data/review/*.csv         待審清單（source_vs_master.csv：原始檔與主總表不一致處）
"""

from __future__ import annotations

import re
import csv
import json
import sys
import warnings
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

from abec import (conferences, config, corrections, crosscheck, dedupe, export, groups, institutions, master,  # noqa: E402
                  pages, people, privacy, reparse, taxa, topics, triage, y2026)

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
    "type_missing": "缺發表形式",
    "not_in_source": "原始檔中找不到（只在主總表）",
    "not_in_master": "主總表沒有（只在原始檔）",
    "ocr_suspect_chars": "OCR 摘要有疑似錯字（見 ocr_suspects.csv）",
    "abstract_damaged_in_source": "原稿摘要本身印壞（看原稿也無法辨識），未收摘要",
    "abstract_missing_in_source": "摘要集缺此篇（或為他篇的重複頁），只有議程資料",
    "abstract_truncated_in_source": "原稿摘要在頁尾截斷",
    "code_misprinted_in_source": "原稿印錯編號，以議程為準",
    "affiliation_list_incomplete_in_source": "作者標到的單位編號在原稿單位清單中沒有列出",
}
FIELD_LABELS = {"title": "題目", "title_en": "英文題目", "authors": "作者", "presenter": "報告者",
                "affiliation": "單位", "type": "發表形式", "code": "編號"}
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
    "ocr_s2t": "OCR 摘要簡體字轉繁體",
    "source_review": "看原稿後更正（corrections/source_review.tsv）",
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


def glyph_lines() -> list[str]:
    """字型對照表壞掉的 PDF（2011、2012）的解碼覆蓋率，取自 sources/cidmaps/*.json。"""
    out = []
    for p in sorted((config.PIPELINE / "abec" / "sources" / "cidmaps").glob("[0-9][0-9][0-9][0-9].json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        uses, kinds = Counter(), Counter()
        for gs in d["fonts"].values():
            for v in gs.values():
                uses[v["how"]] += v["uses"]
                kinds[v["how"]] += 1
        tot = sum(uses.values())
        seen = kinds["vision"] + kinds["human"]
        out.append(f"- {d['year']} PDF 字型解碼（`{p.name}`）：{tot:,} 字中無法解碼 {uses['unknown']} 字（以〓標示）；"
                   f"{(uses['order'] + uses['order>vote'] + uses['offset']) / tot * 100:.1f}% 由 Big5 字形順序推得，"
                   f"不確定的 {seen} 種字形已看原稿判讀確認（`{p.stem}.overrides.json`，"
                   f"其中 {sum(1 for gs in d['fonts'].values() for v in gs.values() if v.get('auto'))} 種更正了自動結果）")
    return out


def source_section(recs, ssum, srev) -> list[str]:
    years = sorted({r["year"] for r in recs})
    n = len(recs)
    orig = sum(1 for r in recs if r.get("source_level") == "original")
    mixed = sum(1 for r in recs if r.get("source_level") == "manual+ocr_abstract")
    dec = Counter(r.get("decision") for r in srev if r["field"] != "record")
    L = ["## 原始檔重新轉出（P4）", "",
         f"- 以原始檔為準：**{orig:,}** 筆（{pct(orig, n)}）",
         f"- 主總表為準、摘要取自 OCR（{'、'.join(str(y) for y in sorted({r['year'] for r in recs if r.get('source_level') == 'manual+ocr_abstract'}))}）："
         f"**{mixed:,}** 筆（{pct(mixed, n)}）。"
         "題目、作者、單位、形式保留主總表，只取摘要、關鍵字與主總表缺的欄位",
         f"- 重做 OCR 並逐頁對照原稿校對、題目作者單位也以原稿為準（"
         f"{'、'.join(str(y) for y, s in sorted(ssum.items()) if s['level'] == 'ocr_proof') or '無'}）："
         f"**{sum(1 for r in recs if r['year'] in {y for y, s in ssum.items() if s['level'] == 'ocr_proof'}):,}** 筆"
         "（data/extra/ocr<年>/proof/，規則見 data/extra/PROOFREADING.md）",
         f"- 沿用人工整理（主總表）：{n - orig - mixed:,} 筆（{pct(n - orig - mixed, n)}）",
         f"- 不一致處的採用：原始檔 {dec.get('source', 0):,} 處、主總表 {dec.get('master', 0):,} 處（`decision` 欄）",
         f"- OCR 摘要：簡體字轉繁體 {sum(1 for r in recs if 'ocr_s2t' in r['changes'])} 筆、"
         f"有疑似錯字 {sum(1 for r in recs if r.get('ocr_suspects'))} 筆（只標記不修改，見 `data/review/ocr_suspects.csv`）",
         f"- 有摘要：**{sum(1 for r in recs if r.get('abstract') or r.get('abstract_en')):,}** 筆",
         *glyph_lines(),
         f"- 原稿頁面圖：{sum(1 for r in recs if r.get('page_images')):,} 筆附有頁面圖（`page_images`，"
         f"AVIF {pages.DPI} dpi，email／電話／地址先塗白；圖檔在 `data/pages/`，不進 git，"
         f"公開網址前綴：{(config.load().get('pages') or {}).get('base_url') or '尚未設定（目前為相對路徑）'}）",
         f"- 原始檔與主總表不一致：{sum(1 for r in srev if r['field'] != 'record'):,} 處"
         f"（明細見 `data/review/source_vs_master.csv`；數位原生年份採用原始檔、OCR 年份採用主總表，供人工審查）", "",
         "| 年 | 摘要來源 | 原始檔篇數 | 對到主總表 | 只在原始檔 | 只在主總表 | 有摘要 | 題目不同 | 作者不同 | 單位不同 | 形式不同 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for y, s in sorted(ssum.items()):
        d = s["diffs"]
        L.append(f"| {y} | {reparse.LEVEL_LABEL.get(s['level'], s['level'])} | {s['source']} | {s['matched']} | "
                 f"{s['source_only']} | {s['master_only']} | {pct(s['abstracts'], s['source'])} | "
                 f"{d.get('title', 0)} | {d.get('authors', 0)} | {d.get('affiliation', 0)} | {d.get('type', 0)} |")
    cats = Counter((r["category"], r.get("needs_review", "")) for r in srev)
    nrev = sum(n for (c, need), n in cats.items() if need)
    L += ["", f"差異分類（`category` 欄）：需要看原稿確認者 **{nrev}** 處（`needs_review` 欄），其餘依規則處理即可。", "",
          "| 分類 | 處數 | 需看原稿 |", "|---|---|---|"]
    for (c, need), n in sorted(cats.items(), key=lambda x: -x[1]):
        L.append(f"| {c} | {n} | {'是' if need else ''} |")
    reviewed = sum(1 for r in srev if r.get("review"))
    if reviewed:
        L.append(f"\n已看原稿判定 {reviewed} 處（`corrections/source_review.tsv`，結果在 `review` 欄）。")
    L += ["", "來源檔：", ""]
    for y, s in sorted(ssum.items()):
        fs = s["files"]
        L.append(f"- {y}：{'、'.join(fs)}" if len(fs) <= 4 else f"- {y}：{len(fs)} 份場次檔（{fs[0]} 等）")
    L += ["", "### 各屆摘要涵蓋率與資料來源", "",
          "| 年 | 筆數 | 有摘要 | 數位原生 | OCR 文字 | 原始檔為準 | 主總表＋OCR 摘要 | 人工整理 |", "|---|---|---|---|---|---|---|---|"]
    for y in years:
        rs = [r for r in recs if r["year"] == y]
        ab = [r for r in rs if r.get("abstract") or r.get("abstract_en")]
        o = sum(1 for r in rs if r.get("source_level") == "original")
        m = sum(1 for r in rs if r.get("source_level") == "manual+ocr_abstract")
        L.append(f"| {y} | {len(rs)} | {pct(len(ab), len(rs))} | "
                 f"{sum(1 for r in ab if r.get('abstract_level') == 'digital')} | "
                 f"{sum(1 for r in ab if r.get('abstract_level') == 'ocr')} | {o} | {m} | {len(rs) - o - m} |")
    L.append("")
    return L


def report(recs, confs, xsum, xrev, duprev, unused, ssum=None, srev=None) -> str:
    years = sorted({r["year"] for r in recs})
    exp = {c["year"]: c.get("expected_counts") for c in confs}
    L = ["# 資料品質報告", "",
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
    L += ["", "「舊統計總數」來自主總表的「各屆投稿篇數」工作表，與實際筆數不同的年份需要追查。", ""]
    if ssum is not None:
        L += source_section(recs, ssum, srev)
    L += ["## 自動修正", "", "| 修正 | 筆數 |", "|---|---|"]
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
          f"- 2018 年仍有 {n2018} 筆發表形式未定：都是主總表的報名紀錄、摘要集中找不到（可能撤稿）。",
          "- 2021 年的場次 PDF 只印組別代碼（O-A、P-B…），沒有組別名稱與會議日期，需向主辦單位徵集。",
          "- 2026 年 7 篇摘要在摘要集原稿上就印壞了（兩個版本相同，看原稿也無法辨識），未收摘要；"
          "PJ18 的摘要不在摘要集中（該頁是 PJ17 的重複頁）。",
          "- 2020 年手冊有 38 頁文字層損毀，改以 OCR 校對（`data/extra/ocr2020/proof.json`）；OM19 只有議程，沒有摘要頁。",
          "- 2025 年查無舉辦紀錄。",
          "- 1993–2008、2010、2014、2015 尚未以原始檔重新轉出（P8 處理掃描圖；2010、2015 沒有原始檔）。",
          "- 摘要是否公開仍待主辦單位確認；摘要已放在 `data/presentations.json`，但不要 push。",
          "- 人名尚未合併（同一人的不同寫法、中英文名），在 P6 處理。", ""]
    return "\n".join(L)


def base_records(cfg):
    """P1 的紀錄：主總表（交叉比對、人工修正、去重）＋ 2026 舊解析結果。"""
    raw = config.path(cfg["sources"]["raw_main"])
    extra = config.path(cfg["sources"]["raw_extra"])
    recs = master.load(raw / cfg["files"]["master"])
    xrev, xsum = crosscheck.run(recs, [raw, extra])
    unused = corrections.apply(recs, config.REPO / "corrections" / "titles.yaml")
    recs, duprev = dedupe.run(recs)
    recs += y2026.load(config.path(cfg["sources"]["y2026"]) / cfg["files"]["y2026_json"])
    return recs, xrev, xsum, unused, duprev


def main():
    cfg = config.load()
    raw = config.path(cfg["sources"]["raw_main"])
    extra = config.path(cfg["sources"]["raw_extra"])
    out = config.path(cfg["output"]["dir"])
    review_dir = config.path(cfg["output"]["review_dir"])

    recs, xrev, xsum, unused, duprev = base_records(cfg)
    only = [int(a) for a in sys.argv[1:] if a.isdigit()]  # 例：build.py 2009 2017（只重轉這些年，除錯用）
    recs, srev, ssum = reparse.run(recs, cfg, only or None)
    # 2011：場地總覽（舊筆電資料）提供的時段、場地；session 在這裡是時段場次，存成 slot
    from abec.sources import sched2011
    hit = 0
    for code, sch in sched2011.schedule(cfg).items():
        for r in recs:
            if r["year"] == 2011 and r.get("code") == code:
                reparse._schedule({"day": sch.get("day"), "time": sch.get("time"), "room": sch.get("room"),
                                   "slot": sch.get("session")}, r)
                hit += 1
    print(f"2011 場地與時段：{hit} 篇")
    # 編號寫明是專題演講（「KY1 專題演講」、KY 開頭）卻被標成口頭報告的，改為專題演講（2015）
    n_ky = 0
    for r in recs:
        code = (r.get("code") or "").strip()
        if r.get("type") == "oral" and (re.match(r"KY\d", code) or "專題演講" in code):
            r["type"] = "keynote"
            n_ky += 1
    print(f"編號為專題演講而改正形式：{n_ky} 篇")
    triage.apply(srev, {y for y, s in ssum.items() if s["level"] == "ocr"})
    n_verdicts = triage.apply_verdicts(recs)
    # 早年摘要補齊（pipeline/tools/ocr_abstracts.py：掃描摘要集 OCR 後依題目對應），只補原本沒有摘要的篇
    n_ocr = n_proof = 0
    by_id = {r["id"]: r for r in recs}
    # 對照原稿逐篇校對過的版本（<年>.proof.tsv：id、abstract）優先於 OCR 原文
    proof, proof_pages = {}, {}   # 校對時更正的頁碼（OCR 對錯頁或多跨一頁）
    for f in sorted((out / "extra" / "abstracts").glob("*.proof.tsv")):
        with f.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                proof[row["id"]] = row["abstract"]
                if row.get("pages"):
                    proof_pages[row["id"]] = row["pages"]
    for f in sorted(p for p in (out / "extra" / "abstracts").glob("*.tsv") if not p.name.endswith(".proof.tsv")):
        with f.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                r = by_id.get(row["id"])
                if not r or r.get("abstract") or not row["abstract"].strip():
                    continue
                text = proof.get(row["id"], row["abstract"])
                if not text.strip():
                    continue
                r["abstract"] = text.replace("\\n", "\n")
                r["abstract_level"] = "ocr"
                if row["id"] in proof:
                    r["abstract_proofread"] = True
                    n_proof += 1
                r["source_level"] = "manual+ocr_abstract"
                imgs = [f"pages/{r['year']}/ocr-p{int(p):03d}.avif" for p in proof_pages.get(row["id"], row["pages"]).split(",") if p]
                imgs = [i for i in imgs if (out / i).exists()]
                if imgs:
                    r["page_images"] = imgs
                n_ocr += 1
    print(f"早年摘要補齊（OCR）：{n_ocr} 篇，其中 {n_proof} 篇已對照原稿校對")
    # 原稿頁面圖（已用 pipeline/tools/render_pages.py 轉好的才附上）
    base = (cfg.get("pages") or {}).get("base_url", "").rstrip("/")
    for rid, lst in pages.page_refs(recs, cfg).items():
        imgs = [rel for _, _, rel in lst if (out / rel).exists()]
        if imgs:
            next(r for r in recs if r["id"] == rid)["page_images"] = imgs
    # 正式部署（設了 base_url）：原稿圖改成 R2 完整網址（含上面的早年 OCR 頁）。
    # 不能公開的頁（沒有塗白紀錄，或沒有文字層且尚未人工確認，見 pages.publishable）不會上傳，
    # 這裡也不列出，避免網頁出現壞圖。
    if base:
        redacted = pages.publishable(out)
        n_hidden = 0
        for r in recs:
            if "page_images" not in r:
                continue
            imgs = [f"{base}/{rel}" for rel in r["page_images"] if rel in redacted]
            n_hidden += len(r["page_images"]) - len(imgs)
            if imgs:
                r["page_images"] = imgs
            else:
                del r["page_images"]
        print(f"原稿頁面圖網址前綴 {base}；未塗白或未人工確認而不列出 {n_hidden} 張")
    confs = conferences.load(raw / cfg["files"]["master"], raw / cfg["files"]["venues"],
                             raw / cfg["files"]["dates"], config.path(cfg["files"]["legacy_map"]))

    # 個資：移除後再檢查一次，仍有 email／電話就中止
    pii = privacy.scrub(recs)
    privacy.assert_clean(recs)
    if pii:
        print(f"已移除個資 {sum(pii.values())} 處：{', '.join(sorted(pii))}")

    # 分類群、主題、研究者（自動推定，見 pipeline/abec/taxa.py、topics.py、people.py）
    tstat = taxa.run(recs)
    pstat_topics = topics.run(recs)
    # 作者姓名的人工修正（corrections/authors.tsv），在原始檔轉出之後、研究者合併之前套用
    print(f"作者姓名修正：{corrections.apply_authors(recs, config.REPO / 'corrections' / 'authors.tsv')} 處")
    persons, merge_review, pstat = people.run(recs)
    insts, istat = institutions.run(recs)
    # 中文題目的破折號統一為「——」（原稿常用單一的「－」「─」「—」，看起來像「一」）；數字之間的範圍號不動
    dash = re.compile(r"\s*(?<![—－─])[—－─](?![—－─])\s*")
    for r in recs:
        t = r.get("title") or ""
        if re.search(r"[\u4e00-\u9fff]", t):
            r["title"] = dash.sub(lambda m: m.group(0) if re.match(r"\d", t[m.end():m.end() + 1] or "") and re.search(r"\d$", t[:m.start()]) else "——", t)
    # 舊表格把編號讀成浮點數（「79.0」）：還原成整數
    for r in recs:
        c = r.get("code")
        if isinstance(c, str) and c.endswith(".0") and c[:-2].isdigit():
            r["code"] = c[:-2]
    gdata, gstat = groups.run(recs, out)
    print(f"與會人數：{groups.attendance(confs, out)} 屆有紀錄")
    print(f"得獎：{groups.awards(recs, out)} 篇")
    print(f"官方分組：補上 {gstat['filled']} 篇 session，{gstat['mapped']}/{gstat['papers']} 篇對應到跨年學科類別")
    print(f"研究單位：{istat['institutions']} 個機構，{istat['papers_with_institution']} 篇有對應；未辨識單位 {istat['unknown_units']} 筆")
    print(f"分類群 {tstat['tagged']}/{len(recs)}；主題 {pstat_topics['tagged']}/{len(recs)}；"
          f"研究者 {pstat['people']} 位（中英文對應 {pstat['zh_en_links']}、一字之差合併 {pstat['one_char_merged']}）")

    out.mkdir(parents=True, exist_ok=True)
    (out / "people.json").write_text(json.dumps(persons, ensure_ascii=False), encoding="utf-8")
    (out / "institutions.json").write_text(json.dumps(insts, ensure_ascii=False), encoding="utf-8")
    (out / "groups.json").write_text(json.dumps(gdata, ensure_ascii=False, indent=1), encoding="utf-8")
    write_csv(out / "review" / "institutions_unknown.csv", [{"unit": u, "count": n} for u, n in istat["unknown_top"]])
    write_csv(review_dir / "people_merge.csv", merge_review)
    site_url = (cfg.get("site") or {}).get("url", "")
    n_pub = export.run(recs, out / "public", site_url)
    print(f"公開詮釋資料 {n_pub} 筆 → {out / 'public'}")
    (out / "presentations.json").write_text(
        json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "conferences.json").write_text(
        json.dumps(confs, ensure_ascii=False, indent=1), encoding="utf-8")
    write_csv(review_dir / "title_crosscheck.csv", xrev)
    write_csv(review_dir / "duplicates.csv", duprev)
    write_csv(review_dir / "source_vs_master.csv", srev)
    write_csv(review_dir / "ocr_suspects.csv", [
        {"id": r["id"], "year": r["year"], "suspects": " ".join(r["ocr_suspects"]), "title": r["title"],
         "source": f'{r["source_original"]["file"]} {r["source_original"]["page"]}'}
        for r in recs if r.get("ocr_suspects")])
    write_csv(review_dir / "flags.csv", [
        {"id": r["id"], "year": r["year"], "flags": "、".join(FLAG_LABELS.get(f, f) for f in r["flags"]),
         "title": r["title"], "authors_raw": r["raw"].get("authors"), "presenter_raw": r["raw"].get("presenter")}
        for r in recs if r["flags"]])
    (out / "QUALITY_REPORT.md").write_text(report(recs, confs, xsum, xrev, duprev, unused, ssum, srev),
                                           encoding="utf-8")
    print(f"發表 {len(recs)} 筆、屆次 {len(confs)} 屆；待審：題目 {len(xrev)}、重複 {len(duprev)}、"
          f"原始檔與主總表不一致 {sum(1 for r in srev if r['field'] != 'record')}；未套用修正 {len(unused)}")
    for y, s in sorted(ssum.items()):
        print(f"  {y}：原始檔 {s['source']}、對到 {s['matched']}、只在原始檔 {s['source_only']}、"
              f"只在主總表 {s['master_only']}、有摘要 {s['abstracts']}")


if __name__ == "__main__":
    main()
