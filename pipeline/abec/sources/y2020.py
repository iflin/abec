"""2020（第 31 屆，澎湖科技大學，2020-01-14～15）：大會手冊 PDF 一份，議程表與摘要都在裡面。

來源：`補充資料-2026年時補充/2020動物行為與生態學研討會議程_20200102.pdf`（252 頁，各篇 Word 轉出後併檔）。

版面：
  * p.8–9 閉幕演講、p.10–11 開幕演講（沒有編號；演講者、時段、場地依 p.6–7、p.12–13）。
  * p.15–101、p.120 口頭議程表（時間｜編號｜報告者｜題目，上方是「動物行為 I—102 教室」與主持人）；
    p.128、158–159、197、218、232、238 壁報議程表（編號｜報告者｜題目）。◎ 是邀請講員、★ 是學生參與競賽。
  * 其餘每頁一篇，右上角印編號。結構與 2021 相同，沿用 y2021 的解析：題目 → 作者（上標數字是單位編號）
    → 單位 → email 行 → 摘要 → 關鍵字。作者旁的 * 多半是報告者，議程的報告者能在作者中找到時以議程為準。

文字層損毀的頁（38 頁，字型沒有可用的 ToUnicode，抽出來是亂碼）：以 macOS Vision OCR 後逐頁對照原稿校對，
結果在 `data/extra/ocr2020/proof.json`，這些篇標 abstract_level="ocr"、abstract_proofread。

已知原始檔問題：
  * p.89–92 頁首把 OPZ3–6 印成 OPE3–6，以議程編號為準（flag "code_misprinted_in_source"）。
  * OM19（盧昱辰）議程有、摘要集沒有（flag "abstract_missing_in_source"）。
  * 議程時間印錯：OPCE6「16:50-1705」、OFB6「110:5-11:30」，已更正。
  * PPCE30 的摘要在頁尾截斷（flag "abstract_truncated_in_source"），p.190（PPCE31）是掃描圖。
  * PPCE23 與 PCE10 是同一人同題的兩筆議程（林湧倫），兩頁都有摘要，不合併（flag "same_title_in_year"）。
"""

from __future__ import annotations

import json
import re

from . import common as C
from .. import config
from ..reparse import _akey
from .. import normalize as N
from .y2019 import _presenter_from_agenda
from .y2021 import _INST, _MARK, _authors, _body, _clean_affil, _is_affil_start, _is_author_line, _split_title

YEAR = 2020
ABSTRACT_LEVEL = "digital"
STAR = "presenter"

PDF = "2020動物行為與生態學研討會議程_20200102.pdf"
PROOF = config.REPO / "data" / "extra" / "ocr2020" / "proof.json"

ORAL_PAGES = [15, 31, 32, 53, 54, 79, 86, 93, 100, 101, 120]
POSTER_PAGES = {128: "動物行為", 158: "族群與群聚生態", 159: "族群與群聚生態", 197: "保育生態", 218: "生理生態",
                232: "系統分類與遺傳演化", 238: "多項主題"}
FIRST_ABSTRACT, LAST_ABSTRACT = 16, 248
AGENDA_PAGES = set(ORAL_PAGES) | set(POSTER_PAGES) | {127}
POSTER_TIME, POSTER_ROOM = "10:30-14:30", "體育館"

KEYNOTE = {
    "開幕演講": {"pages": [10, 11], "title": "長期生態監測對永續發展的意義及重要性", "speaker": "程一駿",
             "affiliation": "國立臺灣海洋大學海洋生態研究所", "date": "2020-01-14", "time": "14:10-15:00",
             "room": "海科大樓國際會議廳", "skip": 3},
    "閉幕演講": {"pages": [8, 9], "title": "藍碳救地球——氣候變遷下生態永續", "speaker": "林幸助",
             "affiliation": "國立中興大學生命科學系、社團法人臺灣濕地學會、國立中山大學海洋科學系", "date": "2020-01-15",
             "time": "15:10-16:10", "room": "海科大樓國際會議廳", "skip": 6},
}

_ROW = re.compile(r"^\s*(?:(\d[\d:]*-\d[\d:]*)\s+)?((?:OAB|OPCE|OCE|OPE|OPZ|OSPG|OM|OFB|PAB|PPCE|PCE|PPE|PSPG|PM)\d+)\b\s*(.*)$")
_SESSION = re.compile(r"^\s*(\S.*?)\s*—\s*([\d-]+)\s*教室\s*$")
_HEADER = re.compile(r"^\s*((?:OAB|OPCE|OCE|OPE|OPZ|OSPG|OM|OFB|PAB|PPCE|PCE|PPE|PSPG|PM)\d+)\s*$")
_TIME_FIX = {"OPCE6": "16:50-17:05", "OFB6": "11:05-11:30"}
# 報告者欄折行、抽不完整的（英文姓名）
_WHO_FIX = {"OPCE6": "Heard Joseph", "OPCE11": "Yeh Tzu-Hsien★", "OCE6": "Wang Yi Feng", "OCE19": "Tseng Yi-Chin★",
            "OSPG2": "Hsu Yu-Min★", "PPCE30": "Liu Chih-Sheng", "PPCE33": "Tsai Jenn-Kuo", "PPE6": "Oktariansyah Yadi★",
            "PPE7": "吳一鳴/孔繁銓★", "PSPG3": "Chou Kuang-Wen★", "PAB23": "Chang Hsin-Fang"}
_HEADER_FIX = {89: "OPZ3", 90: "OPZ4", 91: "OPZ5", 92: "OPZ6"}
# 沒有「摘要」標題、也沒有 email 行的頁：內文開頭的字串
_BODY_AT = {"OPCE3": "Migratory waterfowl", "PAB17": "在自然環境中", "PAB25": "康氏馬加鰆為臺灣"}
# 版面特殊、規則解不好的作者與單位（看原稿後手動寫）
_FIX = {
    "OM13": {"authors": "林韋齊1*、蔣忠祐2、王筱雯3、邱郁文4、林惠真1,2",  # 上標另有 a–e 對應 email
             "affiliations": ["東海大學生態與環境研究中心", "東海大學生命科學系", "國立成功大學水利及海洋工程學系", "國立嘉義大學生物資源學系"]},
    "OCE17": {"authors": "李苙言1*、黃大駿2、Serge Morand3、Kittipong Chaisiri4、Alexis Ribas5、陳宣汶1"},
    "OM10": {"affiliations": ["國立中興大學生命科學系"]},
    "PPCE17": {"affiliations": ["國立成功大學生命科學系"]},
    "OPCE3": {"affiliations": ["International Program in Animal Vaccine Technology, International College, National Pingtung University of Science and Technology",
                               "Institute of Wildlife Conservation, College of Veterinary Medicine, National Pingtung University of Science and Technology",
                               "Animal Biologics Pilot Production Center, National Pingtung University of Science and Technology",
                               "Research Center for Animal Biologics, National Pingtung University of Science and Technology"]},
    "OPCE1": {"affiliations": ["Institute of Wildlife Conservation, College of Veterinary Medicine, National Pingtung University of Science and Technology",
                               "Animal Biologics Pilot Production Center, National Pingtung University of Science and Technology",
                               "Pingtung Rescue Center for Endanger Wild Animals, National Pingtung University of Science and Technology"]},
}


def _agenda(pages: list[str]) -> list[dict]:
    out = []
    for pno in ORAL_PAGES:
        session = room = None
        if pno == 54:  # p.53 最後一行是場次標題，主持人與內容在 p.54
            session, room = "保育生態 III", "104教室"
        for ln in pages[pno - 1].split("\n"):
            m = _SESSION.match(ln)
            if m:
                session = re.split(r"\s*及", m.group(1))[0].strip()  # 「動物行為 III 及多項主題 IV」
                room = f"{m.group(2)}教室"
                continue
            m = _ROW.match(ln)
            if m and m.group(1):
                out.append(_row(m, pno, "oral", session, room))
    for pno, session in POSTER_PAGES.items():
        for ln in pages[pno - 1].split("\n"):
            m = _ROW.match(ln)
            if m:
                out.append(_row(m, pno, "poster", session, POSTER_ROOM))
    return out


def _row(m, pno, kind, session, room) -> dict:
    tm, code, rest = m.group(1), m.group(2), m.group(3).strip()
    who = _WHO_FIX.get(code) or re.split(r"(?<=[★◎])|\s{2,}|(?<=[" + C.CJK + r"])\s+(?=[" + C.CJK + r"A-Z(])", rest, maxsplit=1)[0].strip()
    if kind == "oral":
        tm = _TIME_FIX.get(code, tm)
        date = "2020-01-15" if int(tm[:2]) < 13 else "2020-01-14"
    else:
        tm, date = POSTER_TIME, "2020-01-15"
    return {"code": code, "type": kind, "session": session, "room": room, "time": tm, "date": date, "page": pno,
            "presenter": who.replace("★", "").replace("◎", "").strip(), "competition": "★" in who}


def _vocab(pages: list[str]) -> set[str]:
    """全書整行內出現過的英文字，判斷行尾連字號是自動斷字（aggres-sive）還是複合字（life-history）。"""
    return {w.lower() for t in pages for w in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*(?![-A-Za-z])", re.sub(r"-[ \t]*\n", " ", t))}


def _dehyphen(lines: list[str], vocab: set[str]) -> list[str]:
    """這本手冊的英文稿有自動斷字：行尾連字號的下半個字提到上一行，只有確定是複合字時才保留連字號。"""
    out = list(lines)
    for i in range(len(out) - 1):
        m = re.search(r"([A-Za-z]+)-\s*$", out[i])
        n = re.match(r"(\s*)([a-z]+)(.*)$", out[i + 1])
        if not m or not n:
            continue
        left, right = m.group(1), n.group(2)
        if f"{left}{right}".lower() in vocab or right.lower() not in vocab or len(left) < 2:
            out[i] = out[i][:m.end(1)] + right
        else:
            out[i] = out[i][:m.end(1)] + "-" + right
        out[i + 1] = n.group(1) + n.group(3).lstrip()
    return out


def _is_names(s: str) -> bool:
    """整行都是姓名（沒有上標時用）。"""
    s = s.strip()
    if _INST.search(s):
        return False
    if N.has_cjk(s):
        return bool(re.fullmatch(rf"[{C.CJK}]{{2,4}}\*?(?:\s*[、，,\s]\s*[{C.CJK}]{{2,4}}\*?)*", s))
    return bool(re.fullmatch(r"[A-Z][\w.'\-]*\*?(?:[ ,]+(?:and )?[A-Z][\w.'\-]*\*?)+", s))


def _join_cjk_name(s: str) -> str:
    """字型切換造成的姓名空白（「張 博翔 1」）。"""
    return re.sub(rf"(?:^|(?<=[、，,\s]))([{C.CJK}])\s+(?=[{C.CJK}]{{1,2}}(?:[\s\d*、，,]|$))", r"\1", s)


def _head(lines: list[str], who: str):
    """題目、作者、單位分開。以議程報告者定位作者行，其次看上標與姓名格式。"""
    ls = []
    for ln in lines:
        s = ln.replace("\x03", " ").rstrip()
        if not s.strip() or re.fullmatch(r"[\s*＊]+", s):
            continue
        if C.EMAIL.search(s) or C.is_pii_line(s) or "@" in s:
            # 同一行的單位接 email（「國立海洋大學 水產養殖系教授 <email>」）
            before = re.split(r"\S*@", s)[0].rstrip()
            if _INST.search(before) and not re.search(r"(?i)e-?mail|通訊作者|corresponding", before):
                ls.append(before)
            break
        ls.append(s)
    while ls and _MARK.match(ls[-1].strip()):
        ls.pop()
    key = lambda t: re.sub(r"\s+", "", N.fold_compat(t).translate(N.VARIANTS))
    names = [key(x) for x in re.split(r"/", who or "") if N.has_cjk(x)]
    au = next((i for i, l in enumerate(ls) if i and names and any(n in key(l) for n in names)), None)
    if au is None:
        au = next((i for i, l in enumerate(ls) if i and not _MARK.match(l.strip()) and not _INST.search(l)
                   and (_is_author_line(l) or _is_names(l))), None)
    if au is None:
        au = next((i for i, l in enumerate(ls) if i and _is_affil_start(l)), len(ls)) - 1
        au = max(au, 1)
    fi = au + 1
    en = []
    while fi < len(ls):
        s = ls[fi].strip()
        if _MARK.match(s) or _INST.search(s) or not (_is_author_line(s) or _is_names(s) or re.search(r"[、，,]$", ls[fi - 1].strip())):
            break
        fi += 1
    author_lines = [_join_cjk_name(l.strip()) for l in ls[au:fi]]
    zh = [l for l in author_lines if N.has_cjk(l)]
    en = [l for l in author_lines if not N.has_cjk(l)]
    if not zh:
        zh, en = en, []
    return ls[:au], zh, en, ls[fi:]


_NUMS = r"\d{1,3}(?:\s*[、,，.\s]\s*\d{1,2})*"


def _nums(s: str, n_max: int) -> list[int]:
    """上標編號；「124」是 1、2、4，「24」在作者沒那麼多時是 2、4。"""
    vals = [int(x) for x in re.findall(r"\d+", s)]
    if len(vals) == 1 and vals[0] > max(n_max, 9):
        return [int(c) for c in str(vals[0])]
    return vals


def _affils(lines: list[str], n_max: int) -> list[str]:
    """單位行 → 依上標編號排列的清單（affiliations[n-1] 是編號 n 的單位，同一單位對多個編號時重複）。"""
    text = " ".join(l.strip() for l in lines)
    if not text:
        return []
    only_marks = [l for l in lines if _MARK.match(l.strip())]
    pat = re.compile(rf"(?:^|(?<=[\s、，,;；.。]))({_NUMS})[.．]?\s*(?=[{C.CJK}A-Z]|$)(?!\d*\s*號)")
    # 上標獨占一行、文字用頓號分開（「1      2」／「東海大學、東海大學」）
    if len(only_marks) == 1 and len(_nums(only_marks[0], n_max)) > 1 and len(lines) == 2 and "、" in lines[1]:
        vals = _nums(only_marks[0], n_max)
        segs = [x.strip() for x in lines[1].split("、")]
        if len(vals) == len(segs):
            return [_clean(s) for s in segs]
    marks = list(pat.finditer(text))
    items: dict[int, str] = {}
    if not marks:
        return [_clean(text)]
    if marks[0].start() > 0 and len(marks) >= 1 and pat.sub("", text[:marks[0].start()]).strip() \
            and _INST.search(text[:marks[0].start()]):
        # 編號排在單位之後（「國立嘉義大學 1 特生中心 2」）
        start = 0
        for m in marks:
            for k in _nums(m.group(1), n_max):
                items[k] = text[start:m.start()]
            start = m.end()
    else:
        for i, m in enumerate(marks):
            seg = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)]
            for k in _nums(m.group(1), n_max):
                items[k] = seg
    items = {k: _clean(v) for k, v in items.items() if v.strip(" 、，,;；.。")}
    if not items:
        return [_clean(text)]
    return [items.get(k, "") for k in range(1, max(items) + 1)]


def _clean(s: str) -> str:
    return C.clean_text(_clean_affil([s]).strip(" 、，,;；.。"))


def _digital(code: str, text: str, pno: int, kind: str, session: str, who: str, vocab: set[str]) -> dict:
    # ǵ、Ǻ 是少數頁的頓號、冒號字形；「關 鍵詞」是字型切換造成的空白
    text = text.replace("\x03", " ").replace("\uf02d", "-").replace("ǵ", "、").replace("Ǻ", "：").replace("關 鍵", "關鍵")
    lines = _dehyphen(text.split("\n"), vocab)
    start = next(i for i, l in enumerate(lines) if l.strip()) + 1  # 去掉頁首編號
    body = lines[start:]
    ai = next((i for i, l in enumerate(body) if re.fullmatch(r"\s*(摘\s*要|Abstract|ABSTRACT)\s*[:：]?\s*", l)), None)
    if ai is not None:
        head = body[:ai]
    else:
        if code in _BODY_AT:  # 沒有「摘要」標題、也沒有 email 行
            ai = next(i for i, l in enumerate(body) if _BODY_AT[code] in l) - 1
        else:  # 沒有「摘要」標題（英文稿）：email／通訊作者行之後就是內文
            pii = [i for i, l in enumerate(body[:40]) if C.is_pii_line(l) or "@" in l]
            if not pii:
                raise ValueError(f"2020 p.{pno} {code} 找不到摘要起點")
            ai = pii[-1]
        head = body[:ai + 1]
    title_lines, zh, en, aff = _head(head, who)
    title, title_en = _split_title(title_lines)
    authors, authors_en = _authors(" ".join(zh)) if zh else ([], [])
    if en:
        authors_en = C.split_authors(" ".join(en))
    for a in authors:  # 上標「12」是 1、2
        a["affil"] = [d for x in a["affil"] for d in ([int(c) for c in str(x)] if x > 9 else [x])]
    n_max = max([x for a in authors for x in a["affil"]] or [1])
    affiliations = _affils(aff, n_max)
    if len(affiliations) == 1 and n_max > 1:  # 只列一個單位、沒有編號，作者卻標了多個編號
        affiliations = affiliations * n_max
    abstract, kz, ke = _body(body[ai + 1:])
    if ke and not kz and (N.has_cjk(" ".join(ke)) or (abstract and not N.has_cjk(abstract))):
        kz, ke = ke, []  # 「Keywords:」後面其實是唯一語言的關鍵字
    fix = _FIX.get(code, {})
    if fix.get("authors"):
        authors, authors_en = _authors(fix["authors"])
        n_max = max([x for a in authors for x in a["affil"]] or [1])
    affiliations = [C.clean_text(a) for a in fix["affiliations"]] if fix.get("affiliations") else affiliations
    flags = ["affiliation_list_incomplete_in_source"] if n_max > len(affiliations) else []
    return C.record(code=code, type=kind, session=session, title=title, title_en=title_en, authors=authors,
                    authors_en=authors_en, affiliations=affiliations, abstract=abstract, keywords=kz, keywords_en=ke,
                    file=PDF, page=pno, flags=flags)


def _proofed(code: str, p: dict, pno: int, kind: str, session: str) -> dict:
    authors, authors_en = _authors(p["authors"]) if p.get("authors") else ([], [])
    if p.get("authors_en"):
        authors_en = C.split_authors(p["authors_en"])
    for a in authors + authors_en:  # 上標「12」是 1、2
        a["affil"] = [d for x in a["affil"] for d in ([int(c) for c in str(x)] if x > 9 else [x])]
    rec = C.record(code=code, type=kind, session=session, title=C.clean_title(p["title"]),
                   title_en=C.clean_text(p["title_en"], tai=False) if p.get("title_en") else None,
                   authors=authors, authors_en=authors_en, affiliations=[C.clean_text(a) for a in p.get("affiliations") or []],
                   abstract=C.clean_abstract(p.get("abstract")), abstract_en=C.clean_abstract(p.get("abstract_en")),
                   keywords=p.get("keywords") or [], keywords_en=p.get("keywords_en") or [], file=PDF, page=pno,
                   flags=p.get("flags") or [])
    rec["abstract_level"], rec["abstract_proofread"] = "ocr", True
    return rec


def _keynote(pages: list[str], label: str, k: dict) -> dict:
    lines = [l for pno in k["pages"] for l in pages[pno - 1].split("\n") if l.strip()][k["skip"]:]
    text = C.clean_abstract("\n".join(C.join_lines(p.split("\n"))
                                      for p in _paragraphs(lines)))
    rec = C.record(type="keynote", session=label, title=k["title"],
                   authors=[{"name": k["speaker"], "affil": [1], "presenter": True}],
                   affiliations=[k["affiliation"]], abstract=text, file=PDF, page=k["pages"][0])
    rec.update(date=k["date"], time=k["time"], room=k["room"])
    return rec


def _paragraphs(lines: list[str]) -> list[str]:
    """演講摘要以首行縮排分段。"""
    base = min(len(l) - len(l.lstrip()) for l in lines)
    paras: list[list[str]] = []
    for l in lines:
        if not paras or len(l) - len(l.lstrip()) >= base + 2:
            paras.append([])
        paras[-1].append(l)
    return ["\n".join(p) for p in paras]


def extract(cfg) -> list[dict]:
    pages = C.pdf_pages(C.raw_supplement(cfg) / PDF, layout=True)
    proof = json.loads(PROOF.read_text(encoding="utf-8")) if PROOF.exists() else {}
    agenda = {a["code"]: a for a in _agenda(pages)}
    vocab = _vocab(pages)
    out = [_keynote(pages, label, k) for label, k in KEYNOTE.items()]
    seen = set()
    for pno in range(FIRST_ABSTRACT, LAST_ABSTRACT + 1):
        if pno in AGENDA_PAGES:
            continue
        text = pages[pno - 1]
        first = next((l for l in text.split("\n") if l.strip()), "")
        m = _HEADER.match(first)
        if not m:
            raise ValueError(f"2020 p.{pno} 沒有編號：{first!r}")
        code = _HEADER_FIX.get(pno, m.group(1))
        ag = agenda.get(code)
        if ag is None or code in seen:
            raise ValueError(f"2020 p.{pno} 編號 {code} 對不到議程或重複")
        seen.add(code)
        p = proof.get(str(pno))
        rec = _proofed(code, p, pno, ag["type"], ag["session"]) if p else _digital(code, text, pno, ag["type"], ag["session"], ag["presenter"], vocab)
        if pno in _HEADER_FIX:
            rec["flags"] = sorted(set(rec["flags"]) | {"code_misprinted_in_source"})
        _presenter_from_agenda(rec, ag["presenter"])
        if not N.has_cjk(ag["presenter"]):  # 議程的英文姓名（姓在前，「Yeh Tzu-Hsien」）
            hits = [a for a in rec["authors"] if _akey(a["name"]) == _akey(ag["presenter"])]
            for a in rec["authors"]:
                a["presenter"] = a in hits if hits else a["presenter"]
        rec.update(date=ag["date"], time=ag["time"], room=ag["room"], competition=ag["competition"],
                   agenda_presenter=ag["presenter"], agenda_page=ag["page"])
        out.append(rec)
    for code, a in agenda.items():
        if code in seen:
            continue
        title = next(l for l in pages[a["page"] - 1].split("\n") if re.search(rf"\b{code}\b", l))
        title = re.split(r"\s{2,}", title.split(code, 1)[1].strip())[-1]
        out.append({**C.record(code=code, type=a["type"], session=a["session"], title=C.clean_title(title),
                               authors=[{"name": a["presenter"], "affil": [], "presenter": True}],
                               file=PDF, page=a["page"], flags=["abstract_missing_in_source"]),
                    "date": a["date"], "time": a["time"], "room": a["room"], "competition": a["competition"],
                    "agenda_presenter": a["presenter"], "agenda_page": a["page"]})
    titles: dict[str, list[dict]] = {}
    for r in out:
        titles.setdefault(re.sub(r"\W+", "", r.get("title") or ""), []).append(r)
    for rs in titles.values():
        if len(rs) > 1:
            for r in rs:
                r["flags"] = sorted(set(r["flags"]) | {"same_title_in_year"})
    return out
