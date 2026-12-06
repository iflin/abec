"""P4：把原始檔重新轉出的紀錄對應到既有紀錄（主總表／2026 舊解析），以原始檔為準更新。

對應順序：
  1. 議程編號（模組設 MATCH_BY_CODE = True 時，例如 2026）
  2. 題目完全相同（中文或英文，去標點空白後比較）
  3. 題目相似度 ≥ 0.8，或一邊是另一邊的前段（主總表題目被截斷）
  4. 作者相同且題目相似度 ≥ 0.6
  5. 剩下的紀錄：議程編號相同（一對一）
  6. 剩下的紀錄：主總表第一作者只出現在一筆原始檔紀錄中（一對一）
沒對上的主總表紀錄若與已對上的紀錄同題（主總表自己的重複登錄），併入該筆（merged_ids）。
對不到的原始檔紀錄新增為新紀錄；對不到的既有紀錄保留（source_level = "manual"）並列入待審。

兩邊不一致的欄位寫入 data/review/source_vs_master.csv，不以主總表覆蓋原始檔。
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections import Counter

from . import normalize as N
from . import sources

# 主總表上與題目、作者有關、會在原始檔更新後失效的標記
_STALE_FLAGS = {"title_truncated", "lost_char", "simplified_char", "binomial_glued", "title_missing",
                "author_lost_char", "author_bopomofo", "author_suspicious_length", "authors_missing",
                "presenter_not_in_authors", "presenter_name_language_differs", "authors_need_reparse",
                "authors_from_presenter_only", "title_differs_from_year_file"}

LEVEL_LABEL = {"digital": "數位原生", "ocr": "OCR 文字", "ocr_proof": "OCR＋逐字校對", "none": "無摘要"}


def tkey(t) -> str:
    # 「台」「臺」視為同字（題目依原文保留兩種寫法）
    return re.sub(r"[\s\W_]+", "", t or "").lower().replace("台", "臺")


def _ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _prefix(a: str, b: str) -> bool:
    if not a or not b:
        return False
    s, l = (a, b) if len(a) <= len(b) else (b, a)
    return len(s) >= 8 and l.startswith(s)


def _akey(name: str) -> str:
    """作者比對鍵；英文名不計姓名順序（「Huang Chen-Yen」＝「Chen-Yen Huang」），
    連字號旁的空白不計（「Yu- Shan」＝「Yu-Shan」）。"""
    name = unicodedata.normalize("NFC", re.sub(r"\s*-\s*", "-", (name or "").replace("ꞏ", "·")))
    if N.has_cjk(name):
        return N.name_key(name)
    return "".join(sorted(N.name_key(t) for t in re.split(r"[\s,]+", name) if t))


def _merge_split_names(authors, master_authors):
    """原始檔把一個姓名拆成兩位作者（日文名「小島 渉」、英文「Lin, Chinh Lun」）：
    相鄰兩位合起來等於主總表的某位作者、而且各自都不在主總表中時，合併。"""
    mk = {_akey(m["name"]): m["name"] for m in master_authors or []}
    out, i = [], 0
    while i < len(authors):
        a = authors[i]
        if i + 1 < len(authors):
            b = authors[i + 1]
            for sep in ("", " "):
                joined = a["name"] + sep + b["name"]
                if _akey(joined) in mk and _akey(a["name"]) not in mk and _akey(b["name"]) not in mk:
                    a = dict(a, name=mk[_akey(joined)], presenter=a.get("presenter") or b.get("presenter"),
                             merged_from=[a["name"], b["name"]])
                    if b.get("corresponding"):
                        a["corresponding"] = True
                    i += 1
                    break
        out.append(a)
        i += 1
    return out


def _akeys(authors) -> set:
    return {_akey(a["name"]) for a in authors or []}


def _code_key(c) -> str:
    """「A-01」＝「A01」＝「A1」。"""
    return ".".join(t if t.isalpha() else str(int(t))
                    for t in re.findall(r"[A-Za-z]+|\d+", str(c or "").upper()))


def _keys(r) -> list[str]:
    return [k for k in (tkey(r.get("title")), tkey(r.get("title_en"))) if k]


def _score(src, rec) -> float:
    best = 0.0
    for a in _keys(src):
        for b in _keys(rec):
            if a == b:
                return 1.0
            if _prefix(a, b):
                best = max(best, 0.95)
            best = max(best, _ratio(a, b))
    return best


def match(srcs: list[dict], recs: list[dict], by_code: bool = False):
    """回傳 (pairs[(src_i, rec_i, score, how)], 未對到的 src_i, 未對到的 rec_i)。"""
    pairs = []
    used_s, used_r = set(), set()
    if by_code:
        codes = {}
        for j, r in enumerate(recs):
            if r.get("code"):
                codes.setdefault(_code_key(r["code"]), j)
        for i, s in enumerate(srcs):
            j = codes.get(_code_key(s.get("code")))
            if j is not None and j not in used_r:
                pairs.append((i, j, _score(s, recs[j]), "code"))
                used_s.add(i)
                used_r.add(j)
    # 題目完全相同
    index = {}
    for j, r in enumerate(recs):
        if j in used_r:
            continue
        for k in _keys(r):
            index.setdefault(k, []).append(j)
    for i, s in enumerate(srcs):
        if i in used_s:
            continue
        for k in _keys(s):
            js = [j for j in index.get(k, []) if j not in used_r]
            if js:
                pairs.append((i, js[0], 1.0, "exact"))
                used_s.add(i)
                used_r.add(js[0])
                break
    # 相似題目：全部候選依分數由高到低指派
    cands = []
    for i, s in enumerate(srcs):
        if i in used_s:
            continue
        sa = _akeys(s.get("authors")) | _akeys(s.get("authors_en"))
        for j, r in enumerate(recs):
            if j in used_r:
                continue
            sc = _score(s, r)
            if sc >= 0.8:
                cands.append((sc, i, j, "fuzzy"))
            elif sc >= 0.6 and sa & _akeys(r.get("authors")):
                cands.append((sc + 0.1, i, j, "fuzzy+authors"))
    for sc, i, j, how in sorted(cands, key=lambda x: -x[0]):
        if i in used_s or j in used_r:
            continue
        pairs.append((i, j, round(min(sc, 1.0), 3), how))
        used_s.add(i)
        used_r.add(j)
    # 剩下的紀錄：議程編號相同（中英文題目不同時，如 2011 PA32）
    codes_r = {}
    for j, r in enumerate(recs):
        if j not in used_r and r.get("code"):
            codes_r.setdefault(_code_key(r["code"]), []).append(j)
    for i, sr in enumerate(srcs):
        if i in used_s or not sr.get("code"):
            continue
        js = [j for j in codes_r.get(_code_key(sr["code"]), []) if j not in used_r]
        if len(js) == 1:
            pairs.append((i, js[0], round(_score(sr, recs[js[0]]), 3), "code"))
            used_s.add(i)
            used_r.add(js[0])
    # 題目改寫（加學名、改英文題目、主總表題目誤植）：剩下的紀錄中，主總表第一作者
    # 只出現在一筆原始檔紀錄的作者中、且該原始檔紀錄也只對應這一筆時配對
    def first(r):
        a = r.get("authors") or []
        return _akey(a[0]["name"]) if a else None
    left_s = [i for i in range(len(srcs)) if i not in used_s]
    left_r = [j for j in range(len(recs)) if j not in used_r]
    s_auth = {i: _akeys(srcs[i].get("authors")) | _akeys(srcs[i].get("authors_en")) for i in left_s}
    by_r = {j: [i for i in left_s if first(recs[j]) and first(recs[j]) in s_auth[i]] for j in left_r}
    by_s = {}
    for j, its in by_r.items():
        for i in its:
            by_s.setdefault(i, []).append(j)
    for j, its in by_r.items():
        if len(its) == 1 and len(by_s[its[0]]) == 1:
            i = its[0]
            pairs.append((i, j, round(_score(srcs[i], recs[j]), 3), "first_author"))
            used_s.add(i)
            used_r.add(j)
    return (pairs, [i for i in range(len(srcs)) if i not in used_s],
            [j for j in range(len(recs)) if j not in used_r])


def _loc(s) -> str:
    p = s.get("page")
    return f'{s.get("file") or ""}' + (f" p.{p}" if isinstance(p, int) else (f" {p}" if p else ""))


def _names(authors) -> str:
    return "、".join(a["name"] for a in authors or [])


def _affil_str(src) -> str:
    out = []
    for a in src.get("affiliations") or []:
        v, _ = N.affiliation(a)
        if v and v not in out:
            out.append(v)
    return "、".join(out)


def _presenter_keys(rec) -> set:
    """既有紀錄的報告者：優先用 raw.presenter（主總表「報告者」欄、2026 議程），否則用作者旗標。"""
    raw = (rec.get("raw") or {}).get("presenter")
    if raw:
        return {_akey(n) for n in re.split(r"[、,，;；/]|\s*[(（)）]\s*", str(raw)) if n.strip()}
    return {_akey(a["name"]) for a in rec.get("authors") or [] if a.get("presenter")}


def _authors_out(src, rec, star, name_fallback=False) -> list[dict]:
    """原始檔作者 → 紀錄格式。

    star = "presenter"：原始檔的 * 是報告者；原始檔沒有標記時沿用既有紀錄的報告者。
    star = "corresponding"：* 是通訊作者（存成 corresponding），報告者一律沿用既有紀錄。"""
    authors = []
    for a in src.get("authors") or []:
        o = {"name": unicodedata.normalize("NFC", a["name"]), "presenter": bool(a.get("presenter")) and star == "presenter"}
        if (star == "corresponding" and a.get("presenter")) or a.get("corresponding"):
            o["corresponding"] = True
        if a.get("affil"):
            o["affil"] = a["affil"]
        authors.append(o)
    authors = _merge_split_names(authors, rec.get("authors"))
    # 原始檔無法解碼的字（〓）：主總表有同長度、其餘字都相同的姓名時，以主總表補字。
    # name_fallback（2011、2012：字型解碼對人名罕用字不可靠）時，只差一個字也採用主總表。
    masters = [m["name"] for m in rec.get("authors") or [] if N.has_cjk(m["name"])]
    for a in authors:
        if not N.has_cjk(a["name"]) or a["name"] in masters:
            continue
        for n in masters:
            if a["name"].replace("〓", "") == n:  # 「周政翰〓」：多出的無法解碼字形
                a["raw_name"], a["name"], a["name_from_master"] = a["name"], n, True
                break
            if len(n) != len(a["name"]):
                continue
            diff = [(x, y) for x, y in zip(a["name"], n) if x != y]
            if all(x == "〓" for x, _ in diff) or (name_fallback and len(diff) == 1):
                a["raw_name"] = a["name"]
                a["name"] = n
                a["name_from_master"] = True
                break
    if authors and not any(a["presenter"] for a in authors):
        pk = _presenter_keys(rec)
        for a in authors:
            if _akey(a["name"]) in pk:
                a["presenter"] = True
    return authors


def _same_script(a, b) -> bool:
    return bool(a) and bool(b) and N.has_cjk(_names(a)) == N.has_cjk(_names(b))


def _diff_rows(rid, year, src, rec, star="presenter") -> list[dict]:
    rows = []

    def add(field, sv, mv, sim=None):
        rows.append({"id": rid, "year": year, "field": field, "source_value": sv, "master_value": mv,
                     "similarity": sim if sim is not None else round(_ratio(tkey(sv), tkey(mv)), 3),
                     "source": _loc(src), "master_source": _master_loc(rec)})

    if src.get("title") and rec.get("title") and tkey(src["title"]) != tkey(rec["title"]) \
            and tkey(src["title"]) != tkey(rec.get("title_en")):
        add("title", src["title"], rec["title"])
    if src.get("title_en") and rec.get("title_en") and tkey(src["title_en"]) != tkey(rec["title_en"]):
        add("title_en", src["title_en"], rec["title_en"])
    for sa in (_merge_split_names(src.get("authors") or [], rec.get("authors")), src.get("authors_en")):
        if _same_script(sa, rec.get("authors")):
            if _akeys(sa) != _akeys(rec["authors"]):
                add("authors", _names(sa), _names(rec["authors"]),
                    round(len(_akeys(sa) & _akeys(rec["authors"])) /
                          max(len(_akeys(sa) | _akeys(rec["authors"])), 1), 3))
            sp = {_akey(a["name"]) for a in sa if a.get("presenter")}
            mp = {_akey(a["name"]) for a in rec["authors"] if a.get("presenter")}
            if star == "presenter" and sp and mp and not (sp & mp):
                add("presenter", "、".join(a["name"] for a in sa if a.get("presenter")),
                    "、".join(a["name"] for a in rec["authors"] if a.get("presenter")))
    sa = _affil_str(src)
    if sa and rec.get("affiliation") and _affil_differs(sa, rec["affiliation"]):
        add("affiliation", sa, rec["affiliation"])
    if src.get("type") and rec.get("type") not in (None, "unknown") and src["type"] != rec["type"]:
        add("type", src["type"], rec["type"], 0)
    if src.get("code") and rec.get("code") and _code_key(src["code"]) != _code_key(rec["code"]):
        add("code", src["code"], rec["code"], 0)
    return rows


_AFFIL_ABBR = [(r"行政院|社團法人|財團法人|國立|私立", ""), (r"農業委員會", "農委會"), (r"研究中心", "中心"),
               (r"學系", "系"), (r"學研究所", "研究所"), (r"生態學與", "生態與"), (r"臺灣", "台灣")]


def _affil_key(s) -> str:
    """單位比對鍵：去掉括號內的英文名稱（「中山大學（National Sun Yat-sen University）」＝「中山大學」），
    統一常見簡稱（行政院農業委員會＝農委會、昆蟲學系＝昆蟲系、研究中心＝中心）。"""
    s = re.sub(r"[（(][^）)]*[A-Za-z][^）)]*[）)]", "", s or "") if N.has_cjk(s) else s
    for a, b in _AFFIL_ABBR:
        s = re.sub(a, b, s)
    return tkey(s)


def _affil_differs(src_affil: str, master_affil: str) -> bool:
    """單位是否值得列入待審：語言不同（原始檔英文、主總表中文）不算；簡稱統一後幾乎相同也不算。"""
    if N.has_cjk(src_affil) != N.has_cjk(master_affil):
        return False
    a, b = _affil_key(src_affil), _affil_key(master_affil)
    return a != b and _ratio(a, b) < 0.9


def _master_loc(rec) -> str:
    s = rec.get("source") or {}
    return f'{s.get("file", "")}' + (f' 列{s["row"]}' if s.get("row") else "")


# OCR 年份由主總表決定的欄位（OCR 錯字多，主總表較可靠）；diff 的 decision 也依此判斷
_OCR_KEEP_MASTER = {"title", "title_en", "authors", "presenter", "affiliation", "type", "code"}


def _ocr_clean(src) -> dict:
    """OCR 摘要與關鍵字：簡轉繁、疑似錯字掃描。"""
    from .sources import common as C
    src = dict(src)
    suspects, n = [], 0
    for k in ("abstract", "abstract_en"):
        if src.get(k):
            src[k], sus, m = C.ocr_fix(src[k])
            suspects += [(k, x) for x in sus]
            n += m
    for k in ("keywords", "keywords_en"):
        out = []
        for w in src.get(k) or []:
            w, sus, m = C.ocr_fix(w)
            suspects += [(k, x) for x in sus]
            n += m
            out.append(w)
        src[k] = out
    src["_ocr_suspects"], src["_ocr_converted"] = suspects, n
    return src


def apply_ocr(src, rec) -> dict:
    """OCR 年份：題目、作者、單位、形式、編號保留主總表，只取摘要、關鍵字，
    以及主總表缺的欄位（英文題目、單位、作者、場次）。"""
    src = _ocr_clean(src)
    rec["raw"]["source"] = {"title": src.get("title"), "title_en": src.get("title_en"),
                            "authors": _names(src.get("authors")), "affiliation": _affil_str(src) or None}
    if src.get("title_en") and not rec.get("title_en"):
        rec["title_en"], _ = N.text(src["title_en"], tai=False)
    if not rec.get("authors") and src.get("authors"):
        rec["authors"] = _authors_out(src, rec, "presenter")
    if not rec.get("affiliation") and src.get("affiliations"):
        rec["affiliation"] = _affil_str(src)
    if not rec.get("session") and src.get("session"):
        rec["session"] = N.text(src["session"])[0]
    if rec.get("type") in (None, "unknown") and src.get("type"):
        rec["type"] = src["type"]
    for k in ("abstract", "abstract_en", "keywords", "keywords_en"):
        if src.get(k):
            rec[k] = src[k]
    flags = set(rec.get("flags") or [])
    if src["_ocr_suspects"]:
        flags.add("ocr_suspect_chars")
    rec["flags"] = sorted(flags)
    rec["ocr_suspects"] = sorted({x for _, x in src["_ocr_suspects"]}) or None
    if not rec["ocr_suspects"]:
        rec.pop("ocr_suspects")
    if src["_ocr_converted"]:
        rec["changes"] = sorted(set(rec.get("changes") or []) | {"ocr_s2t"})
    rec["source_level"] = "manual+ocr_abstract"
    rec["abstract_level"] = "ocr" if rec.get("abstract") or rec.get("abstract_en") else "none"
    rec["source_original"] = {"file": src.get("file"), "page": src.get("page")}
    return rec


def _schedule(src, rec):
    """議程資訊（模組有提供才覆寫）：時段、場地、日期、場次、學生競賽。
    day 可為日（int）或 ISO 日期字串（"2008-01-28"），後者同時設定 month。"""
    for k in ("time", "room", "slot"):
        if src.get(k):
            rec[k] = src[k]
    d = src.get("day") or src.get("date")
    if isinstance(d, str) and re.match(r"\d{4}-\d{2}-\d{2}$", d):
        rec["month"], rec["day"] = int(d[5:7]), int(d[8:10])
    elif isinstance(d, int):
        rec["day"] = d
        if src.get("month"):
            rec["month"] = int(src["month"])
    if src.get("competition") is not None:
        rec["competition"] = bool(src["competition"])


def apply(src, rec, level, star="presenter", name_fallback=False) -> dict:
    """以原始檔欄位更新紀錄（原始檔沒有的欄位沿用既有值）。"""
    rec["raw"]["master"] = {
        "title": rec.get("title"), "title_en": rec.get("title_en"),
        "authors": _names(rec.get("authors")), "affiliation": rec.get("affiliation"),
        "type": rec.get("type"), "code": rec.get("code"), "session": rec.get("session"),
    }
    changed_title = changed_authors = False
    if src.get("title"):
        t, _, f = N.title(src["title"])
        rec["title"] = t
        changed_title = True
        new_title_flags = f
    if src.get("title_en"):
        rec["title_en"], _ = N.text(src["title_en"], tai=False)
    authors = _authors_out(src, rec, star, name_fallback)
    if authors:
        rec["authors"] = authors
        changed_authors = True
    if src.get("authors_en"):
        rec["authors_en"] = [{"name": a["name"], "presenter": bool(a.get("presenter")) and star == "presenter"}
                             for a in src["authors_en"]]
    if src.get("affiliations"):
        rec["affiliation"] = _affil_str(src) or rec.get("affiliation")
        rec["affiliations"] = [N.affiliation(a)[0] for a in src["affiliations"]]
    if src.get("type") and src["type"] != "unknown":
        rec["type"] = src["type"]
    if src.get("code"):
        rec["code"] = src["code"]
    if src.get("session"):
        rec["session"] = N.text(src["session"])[0]
    for k in ("abstract", "abstract_en"):
        if src.get(k):
            rec[k] = src[k]
    for k in ("keywords", "keywords_en"):
        if src.get(k):
            rec[k] = src[k]
    _schedule(src, rec)
    flags = set(rec.get("flags") or [])
    if changed_title or changed_authors:
        flags -= _STALE_FLAGS
        if changed_title:
            flags |= set(new_title_flags)
    if rec.get("type") != "unknown":
        flags -= {"type_from_registration_form", "type_missing"}
    flags |= set(src.get("flags") or [])
    rec["flags"] = sorted(flags)
    rec["source_level"] = "original"
    # 文字層損毀、改以 OCR 校對的篇（2020）在來源紀錄上另標等級
    rec["abstract_level"] = (src.get("abstract_level") or level) if rec.get("abstract") else "none"
    if src.get("abstract_proofread"):
        rec["abstract_proofread"] = True
    rec["source_original"] = {"file": src.get("file"), "page": src.get("page")}
    rec["raw"]["source"] = {"title": src.get("title"), "title_en": src.get("title_en"),
                            "authors": _names(src.get("authors"))}
    return rec


def new_record(year, src, level, rid, star="presenter") -> dict:
    t, _, f = N.title(src.get("title") or src.get("title_en"))
    rec = {
        "id": rid, "year": year, "type": src.get("type") or "unknown", "code": src.get("code"),
        "session": N.text(src["session"])[0] if src.get("session") else None, "session_en": None,
        "competition": None, "award": None, "month": None, "day": None, "duration_min": None,
        "title": t, "title_en": N.text(src["title_en"], tai=False)[0] if src.get("title_en") else None,
        "authors": [], "affiliation": None, "species": [], "abstract": None,
        "raw": {}, "source": {"file": src.get("file"), "page": src.get("page")},
        "changes": [], "flags": f,
    }
    if level == "ocr":
        src = _ocr_clean(src)
        if src["_ocr_suspects"]:
            rec["flags"] = sorted(set(rec["flags"]) | {"ocr_suspect_chars"})
            rec["ocr_suspects"] = sorted({x for _, x in src["_ocr_suspects"]})
    apply(src, rec, level, star)
    rec["raw"].pop("master", None)
    rec["flags"] = sorted(set(rec["flags"]) | {"not_in_master"} if year <= 2018 else set(rec["flags"]))
    return rec


def run(recs: list[dict], cfg: dict, years: list[int] | None = None):
    """回傳 (更新後的紀錄, 不一致清單, 各年摘要統計)。"""
    years = years or sources.available()
    by_year: dict[int, list[dict]] = {}
    for r in recs:
        by_year.setdefault(r["year"], []).append(r)
    review, summary = [], {}
    for r in recs:
        r.setdefault("source_level", "manual")
        r.setdefault("abstract_level", "none")
    added = []
    for y in years:
        mod = sources.module(y)
        level = getattr(mod, "ABSTRACT_LEVEL", "digital")
        # 已對照原稿逐字校對的 OCR 年份（模組 PROOFREAD=True，且校對稿齊全）：題目、作者、單位也以原稿為準，
        # 和數位原生年份一樣；摘要等級仍記 ocr，並標 abstract_proofread
        if level == "ocr" and getattr(mod, "PROOFREAD", False):
            level = "ocr_proof"
        star = getattr(mod, "STAR", "presenter")
        srcs = mod.extract(cfg)
        yrecs = by_year.get(y, [])
        pairs, us, ur = match(srcs, yrecs, getattr(mod, "MATCH_BY_CODE", False))
        hows = Counter(h for _, _, _, h in pairs)
        for i, j, sc, how in pairs:
            rec = yrecs[j]
            rows = _diff_rows(rec["id"], y, srcs[i], rec, star)
            for row in rows:
                row["match"] = f"{how}:{sc}"
                row["decision"] = "master" if level == "ocr" and row["field"] in _OCR_KEEP_MASTER else "source"
                review.append(row)
            if level == "ocr":
                apply_ocr(srcs[i], rec)
                continue
            apply(srcs[i], rec, "ocr" if level == "ocr_proof" else level, star, getattr(mod, "NAME_FALLBACK", False))
            fixed = [a for a in rec["authors"] if a.get("name_from_master")]
            if fixed:
                for row in rows:
                    if row["field"] == "authors":
                        row["decision"] = "source（姓名 " + "、".join(f'{a["raw_name"]}→{a["name"]}' for a in fixed) + " 採主總表）"

        used_ids = {r["id"] for r in recs}
        seq = 0
        for i in us:
            s = srcs[i]
            rid = f"{y}-{s['code']}" if s.get("code") else None
            if not rid or rid in used_ids:
                seq += 1
                rid = f"{y}-S{seq:03d}"
                while rid in used_ids:
                    seq += 1
                    rid = f"{y}-S{seq:03d}"
            used_ids.add(rid)
            rec = new_record(y, s, "ocr" if level == "ocr_proof" else level, rid, star)
            added.append(rec)
            if yrecs:
                review.append({"id": rid, "year": y, "field": "record", "source_value": rec["title"],
                               "master_value": "", "similarity": 0, "source": _loc(s),
                               "master_source": "", "match": "只在原始檔", "decision": "source"})
        # 主總表自己的重複登錄：與已對上的紀錄同題（原題或原始檔題目）→ 併入
        matched = [yrecs[j] for _, j, _, _ in pairs]
        mkeys = {}
        for m in matched:
            for t in (m.get("title"), (m["raw"].get("master") or {}).get("title")):
                if tkey(t):
                    mkeys.setdefault(tkey(t), m)
        dropped = set()
        for j in ur:
            rec = yrecs[j]
            tgt = mkeys.get(tkey(rec.get("title")))
            if tgt is None:
                cand = max(mkeys, key=lambda k: _ratio(k, tkey(rec.get("title"))), default=None)
                if cand and _ratio(cand, tkey(rec.get("title"))) >= 0.9 and \
                        _akeys(rec.get("authors")) & (_akeys(mkeys[cand].get("authors")) |
                                                       _akeys([{"name": n} for n in (mkeys[cand]["raw"].get("master") or {}).get("authors", "").split("、") if n])):
                    tgt = mkeys[cand]
            if tgt is not None:
                tgt.setdefault("merged_ids", []).append(rec["id"])
                dropped.add(rec["id"])
                review.append({"id": rec["id"], "year": y, "field": "record", "source_value": tgt["title"],
                               "master_value": rec["title"], "similarity": 1, "source": "",
                               "master_source": _master_loc(rec), "match": f"主總表重複，併入 {tgt['id']}",
                               "decision": "source"})
        if dropped:
            recs = [r for r in recs if r["id"] not in dropped]
            ur = [j for j in ur if yrecs[j]["id"] not in dropped]
        for j in ur:
            rec = yrecs[j]
            rec["flags"] = sorted(set(rec["flags"]) | {"not_in_source"})
            review.append({"id": rec["id"], "year": y, "field": "record", "source_value": "",
                           "master_value": rec["title"], "similarity": 0, "source": "",
                           "master_source": _master_loc(rec), "match": "只在主總表", "decision": "master"})
        summary[y] = {
            "source": len(srcs), "matched": len(pairs), "by": dict(hows),
            "source_only": len(us), "master_only": len(ur), "master": len(yrecs), "merged_dups": len(dropped),
            "abstracts": sum(1 for s in srcs if s.get("abstract") or s.get("abstract_en")),
            "level": level, "files": sorted({s.get("file") for s in srcs if s.get("file")}),
            "diffs": Counter(r["field"] for r in review if r["year"] == y and r["field"] != "record"),
        }
    recs = recs + added
    recs.sort(key=lambda r: (r["year"], r["id"]))
    return recs, review, summary
