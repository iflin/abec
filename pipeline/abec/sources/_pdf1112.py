"""2011、2012 摘要集 PDF 的共用解析（文字層以 pdfglyph 的對照表解碼）。

版面（兩年相同）：每篇依序為 編號（OA-01、O1-01…）、題目、作者、單位，空一段後是摘要，
最後是「關鍵字：」與「Keywords:」。專題演講在最前面，以「開幕演說／專題演講」標題開頭，
題目字級較大。2012 的題目用粗體字型（Arial-Black、華康楷書粗體），2011 的中文題目與內文
同字型，所以用 OCR 版解析結果（_ocr2011、_ocr2012）當骨架，決定題目占幾行、場次與形式。
"""

from __future__ import annotations

import difflib
import re

import pdfplumber

from . import common as C
from . import pdfglyph as G
from .. import normalize as N

CJK = C.CJK
KW_RE = re.compile(r"^\s*(關鍵字詞|關鍵字|關鍵詞|key\s*-?\s*words?)\s*[:：;；]?\s*", re.I)
EN_KW_RE = re.compile(r"^\s*key\s*-?\s*words?\s*[:：;；]?\s*", re.I)
_AFFIL_WORD = re.compile(r"大學|學院|研究所|學系|研究院|研究中心|中心|博物館|動物園|協會|學會|研究會|保育會|聯盟|中學|國中|國小|高中|"
                         r"試驗所|管理處|公司|保育|基金會|政府|局|署|處|University|Institute|Department|Museum|"
                         r"College|Graduate|School|Laboratory|Center|Centre|Academia|Bureau|Council")
_TITLE_FONT = re.compile(r"Bold|Black|DFKai-XB|W7|Heavy|Ultra")


def tkey(s) -> str:
    return re.sub(r"[\s\W_]+", "", s or "").lower()


def code_key(c) -> str:
    return ".".join(t if t.isalpha() else str(int(t))
                    for t in re.findall(r"[A-Za-z]+|\d+", str(c or "").upper()))


def _ratio(a, b) -> float:
    a, b = tkey(a), tkey(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _is_title_font(ln) -> bool:
    tot = sum(ln["fonts"].values()) or 1
    return sum(n for f, n in ln["fonts"].items() if _TITLE_FONT.search(f)) / tot >= 0.6


# ---------- 切段 ----------

def segments(pdf, year, code_re, keynote_re, last_page=None):
    """全書行流（去頁首、頁碼）依編號或專題演講標題切段。"""
    seg = None
    decode = lambda c: G.decode_char(c, year)  # noqa: E731
    for page in pdf.pages:
        if last_page and page.page_number > last_page:
            break
        lines = G.lines(page, decode)
        if any(ln["text"].startswith("作者索引") for ln in lines[:3]):
            break
        for ln in lines:
            t = ln["text"]
            if ln["top"] < 60 or (ln["top"] > 680 and re.fullmatch(r"\d{1,3}", t)):
                continue
            m = code_re.match(t.replace(" ", ""))
            if m:
                if seg:
                    yield seg
                seg = {"code": t.replace(" ", ""), "keynote": None, "page": page.page_number, "lines": []}
                continue
            if ln["size"] >= 13 and keynote_re.match(t) and (seg is None or seg["keynote"] is not None):
                if seg:
                    yield seg
                seg = {"code": None, "keynote": t, "page": page.page_number, "lines": []}
                continue
            if seg:
                seg["lines"].append(ln)
    if seg:
        yield seg


def _split_head(lines):
    """題目／作者／單位區與摘要之間有較大的行距。"""
    for i in range(1, len(lines)):
        a, b = lines[i - 1], lines[i]
        if b["page"] != a["page"] or b["top"] - a["top"] > 1.85 * max(a["size"], 9):
            return lines[:i], lines[i:]
    return lines, []


# ---------- 作者與單位 ----------

def _is_affil_line(t: str) -> bool:
    if re.match(r"^\d{1,2}\s*[^\d\s,、*#]", t) and not re.match(r"^\d{4}", t):
        return True
    return bool(_AFFIL_WORD.search(t)) and not re.search(r"[#*＊]", t)


def _people(lines):
    auth, affil = [], []
    for t in lines:
        if C.is_pii_line(t):
            continue
        if not auth:
            auth.append(t)
        elif not affil and not _is_affil_line(t):
            auth.append(t)
        else:
            affil.append(t)
    return auth, affil


_BILINGUAL = re.compile(rf"^(?P<en>[A-Za-z][A-Za-z.\-’' ]+?)\s*[（(]\s*(?P<zh>[{CJK}]{{2,4}})\s*[)）]\s*(?P<m>[\d,，*＊#\s]*)$")


def _marks(m: str, star: str):
    pres = "#" in m or ("*" in m or "＊" in m) and star == "presenter"
    corr = ("*" in m or "＊" in m) and star != "presenter"
    return [int(x) for x in re.findall(r"\d+", m)], pres, corr


def parse_authors(s: str, star: str):
    """回傳 (authors, authors_en)。2012 有「Yu-Ching Tsai (蔡餘慶)#1、…」的中英對照格式。"""
    s = N.clean_space(N.fold_compat(s).translate(C._SUPMAP), join_cjk=False)
    s = re.sub(r"\s*([#*＊])\s*", r"\1", s)
    s = re.sub(r"(?<=[A-Za-z]) +-(?=[A-Z])", "-", s)  # 「Chung -Hsin」
    s = s.replace("¸", "")
    s = re.sub(r"([#*＊\d])〓", r"\1", s)  # 上標後無法解碼的字形（符號字型），不是姓名的一部分
    s = re.sub(r"\b([A-Za-z][A-Za-z\-]*),\s*([A-Za-z][A-Za-z\-]*)\s*(?=[（(])", r"\1 \2", s)  # 「I-Ming, Liu (劉翼鳴)」
    s = re.sub(r"([)）][\d#*＊]*(?:,\d+)*)\s*,\s*(?=[A-Z])", r"\1、", s)  # 中英對照項目之間用逗號
    items = re.split(r"\s*[、;；]\s*", s)
    if sum(bool(_BILINGUAL.match(it.strip())) for it in items) >= max(1, len(items) // 2):
        zh, en = [], []
        for item in items:
            m = _BILINGUAL.match(item.strip())
            if not m:
                sub, _ = parse_authors(item, star)
                zh += sub
                continue
            affil, pres, corr = _marks(m.group("m"), star)
            for lst, name in ((zh, m.group("zh")), (en, N.clean_space(m.group("en")))):
                a = {"name": name, "affil": affil, "presenter": pres}
                if corr:
                    a["corresponding"] = True
                lst.append(a)
        return zh, en
    out = []
    if N.has_cjk(s):
        items = re.split(r"\s*[、，,；;]\s*(?=[^\d\s*#＊,])|\s+(?=[" + CJK + r"])", s)
    else:
        s = re.sub(r"\s+and\s+|\s*&\s*", ", ", s)
        items = re.split(r"\s*[,;，、]\s*(?=[A-Z])", s)
    for it in items:
        it = it.strip(" ,，、;；")
        m = re.match(r"^(.*?)\s*([\d,\s*＊#]*)$", it)
        name, mk = (m.group(1), m.group(2)) if m else (it, "")
        name = re.sub(r"[¸]", "", name).strip(" *＊#")
        if not name:
            continue
        if re.fullmatch(f"[{CJK} ]+", name):
            name = name.replace(" ", "")
        affil, pres, corr = _marks(mk + ("#" if "#" in it else "") + ("*" if "*" in it else ""), star)
        a = {"name": name, "affil": affil, "presenter": pres}
        if corr:
            a["corresponding"] = True
        out.append(a)
    return out, []


def parse_affiliations(lines) -> list[str]:
    """「1國立清華大學系統神經科學研究所;2國立清華大學生命科學系」與續行 → 依編號排列的清單。"""
    joined = ""
    for t in lines:
        if not joined:
            joined = t
        elif re.match(r"^\d{1,2}\s*\D", t) or re.search(r"[;；、]$", joined):
            joined += ";" + t
        else:
            joined += ("" if N.has_cjk(joined[-1:]) and N.has_cjk(t[:1]) else " ") + t
    parts = re.split(r"\s*[;；﹔]\s*|、(?=\d)|\s+(?=\d{1,2}[^\d\s,.])", joined)
    items: dict[int, str] = {}
    for p in parts:
        p = p.strip(" ,，、")
        if not p or C.is_pii_line(p):
            continue
        m = re.match(r"^(\d{1,2})\s*(\D.*)$", p)
        k, v = (int(m.group(1)), m.group(2)) if m else ((max(items) + 1) if items else 1, p)
        if k in items:
            k = max(items) + 1
        v = re.sub(r"\s*[,，]?\s*\d{3,6}\s*[,，]?\s*(?=Taiwan|$)", " ", v).strip(" ,，")
        items[k] = v
    return [C.clean_text(items[k]) for k in sorted(items)]


# ---------- 摘要與關鍵字 ----------

def _body_text(lines) -> str:
    """摘要行接回段落：行距或縮排明顯較大時視為新段落。"""
    if not lines:
        return ""
    x_min = min(ln["x0"] for ln in lines)
    out = []
    for i, ln in enumerate(lines):
        if i:
            prev = lines[i - 1]
            gap = ln["top"] - prev["top"] if ln["page"] == prev["page"] else 0
            if gap > 1.6 * ln["size"] or ln["x0"] - x_min > 1.5 * ln["size"]:
                out.append("")
        out.append(ln["text"])
    return C.join_lines(out)


def split_body(lines):
    """摘要／中文關鍵字／英文關鍵字。關鍵字可能跨行。"""
    body, kw_zh, kw_en, state = [], [], [], "body"
    for ln in lines:
        t = ln["text"]
        if C.is_pii_line(t):
            continue
        if EN_KW_RE.match(t):
            state = "en"
            kw_en.append(EN_KW_RE.sub("", t))
            continue
        if KW_RE.match(t):
            state = "zh"
            rest = KW_RE.sub("", t)
            (kw_zh if N.has_cjk(rest) or not rest else kw_en).append(rest)
            continue
        if state == "body":
            body.append(ln)
        elif state == "zh":
            if kw_zh and not N.has_cjk(t) and re.search(r"[A-Za-z]{3}", t):
                state = "en"  # 中文關鍵字後、沒有標題的英文關鍵字行
                kw_en.append(t)
            else:
                kw_zh.append(t)
        else:
            kw_en.append(t)
    zh = C.split_keywords(C.join_lines(kw_zh)) if kw_zh else []
    en = C.split_keywords(C.join_lines(kw_en)) if kw_en else []
    if zh and not any(N.has_cjk(k) for k in zh):
        en, zh = zh + en, []
    return body, zh, en


# ---------- 組合 ----------

def _choose_title(head, sk):
    """題目行數：粗體字型連續行；沒有粗體時，以 OCR 骨架題目找最相近的前 k 行。"""
    n_bold = 0
    for ln in head:
        if _is_title_font(ln):
            n_bold += 1
        else:
            break
    if n_bold and n_bold < len(head):
        return n_bold
    if sk:
        target = " ".join(x for x in (sk.get("title"), sk.get("title_en")) if x)
        best, bk = -1.0, 1
        for k in range(1, min(4, len(head) - 1) + 1):
            t = " ".join(ln["text"] for ln in head[:k])
            sc = max(_ratio(t, target), _ratio(t, sk.get("title")), _ratio(t, sk.get("title_en")))
            if sc > best + 0.02:
                best, bk = sc, k
        return bk
    k = 1
    while k < len(head) - 1 and not re.search(r"[#*＊、,]", head[k]["text"]):
        k += 1
    return k


def _titles(lines):
    zh = [ln["text"] for ln in lines if N.has_cjk(ln["text"])]
    en = [ln["text"] for ln in lines if not N.has_cjk(ln["text"])]
    if zh and en and len(" ".join(en)) > 20:
        return C.join_lines(zh), " ".join(en)
    return C.join_lines([ln["text"] for ln in lines]), None


def parse_regular(seg, sk, star, file):
    head, rest = _split_head(seg["lines"])
    if len(head) < 2:
        return None
    k = _choose_title(head, sk)
    # 題目續行：下一行沒有作者分隔或標記、也不像單位、長度又超過一般姓名（如「土壤深度與捕捉效率之探討」）
    while k < len(head) - 1:
        t = head[k]["text"]
        in_sk = sk and tkey(t) and tkey(t) in tkey(" ".join(x for x in (sk.get("title"), sk.get("title_en")) if x))
        if not in_sk and (not N.has_cjk(t) or re.search(r"[、,，*＊#\d]", t) or _is_affil_line(t)
                          or len(re.sub(r"\s", "", t)) <= 5):
            break
        k += 1
    title, title_en = _titles(head[:k])
    auth_lines, affil_lines = _people([ln["text"] for ln in head[k:]])
    auth_s = ""
    for t in auth_lines:  # 跨行的作者：中文接中文不加空白（「(林」＋「宗岐)2」）
        auth_s += ("" if not auth_s or (N.has_cjk(auth_s[-1]) and N.has_cjk(t[:1])) else " ") + t
    authors, authors_en = parse_authors(auth_s, star) if auth_s else ([], [])
    body, kw_zh, kw_en = split_body(rest)
    code = seg["code"]
    return C.record(
        code=code,
        type="poster" if code.startswith("P") else "oral",
        session=(sk or {}).get("session"),
        title=C.clean_title(title) if title else None,
        title_en=C.clean_text(title_en, tai=False) if title_en else None,
        authors=authors, authors_en=authors_en,
        affiliations=parse_affiliations(affil_lines),
        abstract=C.clean_abstract(_body_text(body)),
        keywords=kw_zh, keywords_en=kw_en,
        file=file, page=seg["page"],
    )


def parse_keynote(seg, star, file):
    lines = seg["lines"]
    if not lines:
        return None
    body_size = sorted(ln["size"] for ln in lines)[len(lines) // 2]
    k = 0
    while k < len(lines) and lines[k]["size"] > body_size + 1:
        k += 1
    title_lines = lines[:k]
    # 講者（一行）→ 單位（字級比內文小）→ 摘要
    rest = lines[k:]
    speaker = rest[0]["text"] if rest else ""
    j = 1
    while j < len(rest) and rest[j]["size"] < body_size - 1 and len(rest[j]["text"]) < 60:
        j += 1
    affil = [ln["text"] for ln in rest[1:j]]
    rest = rest[j:]
    # 講者姓名後的職稱、單位後的職稱（「研究員（退休）」「教授」）不列入
    speaker = re.split(r"\s+", speaker.strip())[0]
    affil = [re.split(r"\s+(?=\S*(?:教授|研究員|署長|處長|局長|主任|院長|所長|執行長|理事長))", a)[0] for a in affil]
    body, kw_zh, kw_en = split_body(rest)
    title, title_en = _titles(title_lines)
    authors, _ = parse_authors(speaker, star) if speaker else ([], [])
    for a in authors:
        a["presenter"] = True
    return C.record(
        type="keynote", session=re.sub(r"\s+", "", seg["keynote"]).replace("〓", "") or "專題演講",
        title=C.clean_title(title) if title else None,
        title_en=C.clean_text(title_en, tai=False) if title_en else None,
        authors=authors, affiliations=parse_affiliations(affil),
        abstract=C.clean_abstract(_body_text(body)),
        keywords=kw_zh, keywords_en=kw_en, file=file, page=seg["page"],
    )


def extract(path, year, skeleton, code_re, keynote_re, star) -> list[dict]:
    sk = {code_key(r["code"]): r for r in skeleton if r.get("code")}
    out = []
    with pdfplumber.open(str(path)) as pdf:
        for seg in segments(pdf, year, code_re, keynote_re):
            if seg["code"]:
                r = parse_regular(seg, sk.get(code_key(seg["code"])), star, path.name)
            else:
                r = parse_keynote(seg, star, path.name)
            if r and r.get("title"):
                out.append(r)
    return out
