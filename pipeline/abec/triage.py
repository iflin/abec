"""原始檔與主總表不一致處的自動分類（source_vs_master.csv 的 category、needs_review 欄）。

分類只依兩邊的值判斷，目的是把 500 多處差異分成「不必人工看」與「需要看原稿確認」兩群：
  - 數位原生年份以原始檔為準：主總表的錯字、截斷、作者不全、單位不全，都不必再看。
  - 可能是原始檔解析失誤的（原始檔題目較短、作者較少、作者與主總表完全不同…）才需要看原稿。
  - 2026 的「主總表值」是舊解析程式的輸出（不是人工資料），差異只代表舊程式的錯，不必看。
看過原稿的判定寫在 corrections/source_review.tsv，build 時併入 review 欄（見 load_reviews）。
"""

from __future__ import annotations

import csv
import difflib
import re
import unicodedata

from . import config
from . import normalize as N

REVIEWS = config.REPO / "corrections" / "source_review.tsv"


def _key(s):
    return re.sub(r"[\s\W_]+", "", s or "").lower()


def _names(s):
    s = unicodedata.normalize("NFC", s or "")
    return {re.sub(r"[\s.\-·ꞏ]", "", n).lower() for n in s.split("、") if n.strip()}


def classify(row: dict, ocr_years: set) -> tuple[str, bool]:
    f, y = row["field"], int(row["year"])
    sv, mv = row["source_value"], row["master_value"]
    if f == "record":
        if row["match"] == "只在原始檔":
            return ("主總表未收（原始檔有）", False)
        if row["match"].startswith("主總表重複"):
            return ("主總表重複登錄（已併入）", False)
        return ("摘要集未收（主總表有；專題演講、撤稿或議程外）", False)
    if y == 2026:
        return ("舊解析程式的差異（非人工資料）", False)
    if y in ocr_years and f in ("title", "authors", "affiliation"):
        return ("原始檔為 OCR，採主總表", False)
    if f == "type":
        return ("依議程／摘要集的實際形式", False)
    if f == "code":
        return ("編號不同（原始檔為印刷版）", False)
    if f == "presenter":
        return ("報告者不同", True)
    if f in ("title", "title_en"):
        ks, km = _key(sv), _key(mv)
        if km.startswith(ks) and not N.has_cjk(mv[len(sv):]) and re.search(r"[A-Za-z]{3}", mv[len(sv):]):
            return ("主總表多出內容（如併入英文題目、學名）", False)
        if km.startswith(ks):
            return ("原始檔題目較短（可能解析截斷）", True)
        if ks.startswith(km):
            return ("主總表題目被截斷", False)
        if ks in km:
            return ("主總表多出內容（如併入英文題目、學名）", False)
        if km in ks:
            return ("原始檔多出內容（如加學名、副標）", True)
        if N.has_cjk(sv) != N.has_cjk(mv):
            return ("中英文題目不同", False)
        r = difflib.SequenceMatcher(None, ks, km, autojunk=False).ratio()
        if r >= 0.85:
            return ("個別字不同（主總表錯字或用字差異）", False)
        return ("改題（以印刷版為準）", False)
    if f == "authors":
        S, M = _names(sv), _names(mv)
        if N.has_cjk(sv) != N.has_cjk(mv):
            return ("中英文姓名不同", False)
        if not S & M:
            return ("作者完全不同（主總表可能抄錯列）", True)
        if M < S:
            return ("主總表作者不全", False)
        if S < M:
            return ("原始檔作者較少（可能解析遺漏）", True)
        if len(S) == len(M) and len(S - M) == 1:
            return ("一位作者姓名寫法不同", True)
        return ("作者組成不同", True)
    if f == "affiliation":
        S = set(re.split(r"、", sv))
        M = set(re.split(r"、", mv))
        if M <= S or all(any(m in s for s in S) for m in M):
            return ("主總表單位不全", False)
        if len(M) > len(S):
            return ("原始檔單位較少（可能解析遺漏）", True)
        return ("單位寫法不同", False)
    return ("其他", True)


def load_reviews() -> dict[tuple[str, str], dict]:
    """人工（看原稿）判定：corrections/source_review.tsv，欄位 id、field、verdict、note。

    verdict：source（原始檔正確）／master（主總表正確）／both（兩邊都可接受）／
    fix（兩邊都不對，以 value 欄為準；作者以「、」分隔）。"""
    if not REVIEWS.exists():
        return {}
    with REVIEWS.open(encoding="utf-8") as fh:
        return {(r["id"], r["field"]): r for r in csv.DictReader(fh, delimiter="\t")}


def apply(rows: list[dict], ocr_years: set) -> None:
    reviews = load_reviews()
    for r in rows:
        cat, need = classify(r, ocr_years)
        r["category"] = cat
        rv = reviews.get((r["id"], r["field"]))
        if rv:
            r["review"] = f'{rv["verdict"]}：{rv.get("note", "")}'.rstrip("：")
            need = False
        r["needs_review"] = "是" if need else ""


def apply_verdicts(recs: list[dict]) -> int:
    """把看原稿的判定套用到紀錄：master → 採主總表；fix → 採 value。回傳套用筆數。"""
    by_id = {r["id"]: r for r in recs}
    n = 0
    for (rid, field), rv in load_reviews().items():
        rec = by_id.get(rid)
        if not rec or rv["verdict"] not in ("master", "fix"):
            continue
        master = rec["raw"].get("master") or {}
        if field == "authors":
            names = (rv.get("value") if rv["verdict"] == "fix" else master.get("authors")) or ""
            old = {a["name"]: a for a in rec.get("authors") or []}
            pres = {a["name"] for a in rec.get("authors") or [] if a.get("presenter")}
            new = []
            for i, nm in enumerate(x for x in names.split("、") if x):
                a = dict(old.get(nm) or (rec["authors"][i] if i < len(rec["authors"]) else {}))
                a.update(name=nm, presenter=nm in pres or bool(a.get("presenter")))
                new.append(a)
            rec["authors"] = new
        elif field == "presenter":
            want = set((rv.get("value") if rv["verdict"] == "fix" else rec["raw"].get("presenter") or "").replace("、", ",").split(","))
            for a in rec.get("authors") or []:
                if a.get("presenter") and a["name"] not in want:
                    a["corresponding"] = True
                a["presenter"] = a["name"] in want
        elif field in ("title", "title_en", "affiliation"):
            rec[field] = rv.get("value") if rv["verdict"] == "fix" else master.get(field)
        rec["changes"] = sorted(set(rec.get("changes") or []) | {"source_review"})
        n += 1
    return n
