"""2009：各屆動物行為研討會資料-1/2009/2009-摘要集.pdf（Word 轉出，143 頁）。

版面：每篇依序為 編號（A-01、AP-01…）、中文題目、英文題目、作者、單位、摘要、
Keywords：中文關鍵字、英文關鍵字。第 1–20 頁是轉載《生物科學》的兩篇綜論（非研討會發表），
第 141 頁起是作者索引，都略過。

中文題目使用的 InnMing-Bold 字型沒有 ToUnicode 對應，pdftotext 與 Acrobat 都抽成亂碼；
但它的字碼（CID）規則固定：CID − 257 = Big5 字元序號（每個首碼 157 字），
半形字元則是 CID − 1 = ASCII。
這裡直接用 pdfplumber 取 CID 換回 Big5，因此中文題目也是數位原生文字。
作者行（DFKai）與內文（PMingLiU）的文字層正常，含相容漢字，交給 normalize 處理。
"""

from __future__ import annotations

import re

from . import common as C

YEAR = 2009
ABSTRACT_LEVEL = "digital"
FILE = "2009-摘要集.pdf"
FIRST_PAGE, LAST_PAGE = 21, 140

CODE = re.compile(r"^([A-F])(P?)-(\d{2})$")
HEADER = re.compile(r"^2\s*0\s*0\s*9\s*年?\s*動物行為暨生態")
_CID = re.compile(r"\(cid:(\d+)\)")


def _big5(cid: int) -> str:
    if cid <= 256:  # 半形字元：CID − 1 = ASCII
        return chr(cid - 1) if 32 <= cid - 1 < 127 else ""
    i = cid - 257
    lead, t = 0xA1 + i // 157, i % 157
    trail = 0x40 + t if t < 63 else 0xA1 + t - 63
    try:
        return bytes([lead, trail]).decode("cp950")
    except UnicodeDecodeError:
        return "?"


def _char_text(c) -> str:
    t = c["text"]
    if "InnMing" in c["fontname"]:
        return _CID.sub(lambda m: _big5(int(m.group(1))), t)
    return t


def _role(font: str) -> str:
    if "InnMing" in font:
        return "title_zh"
    if "DFKai" in font:
        return "author"
    if "Bold" in font:
        return "bold"
    if "Italic" in font:
        return "italic"
    return "body"


def _lines(page) -> list[dict]:
    """把字元依 y 座標分行（上標與同一行的斜體會落在 ±4pt 內），行內依 x 排序。"""
    chars = sorted(page.chars, key=lambda c: (c["top"], c["x0"]))
    rows: list[list] = []
    for c in chars:
        if rows and c["top"] - rows[-1][0]["top"] <= 4:
            rows[-1].append(c)
        else:
            rows.append([c])
    out = []
    for row in rows:
        row.sort(key=lambda c: c["x0"])
        text, prev = "", None
        roles = {}
        for c in row:
            t = _char_text(c)
            if prev is not None and t.strip() and not text.endswith(" ") \
                    and c["x0"] - prev["x1"] > 0.3 * c["size"] and re.match(r"[\x21-\x7e]", t) \
                    and re.search(r"[\x21-\x7e]$", text):
                text += " "
            text += t
            if t.strip():
                r = _role(c["fontname"])
                roles[r] = roles.get(r, 0) + 1
            prev = c
        text = C.N.fold_compat(text).strip()
        if text:
            role = "title_zh" if "title_zh" in roles else \
                "author" if roles.get("author", 0) >= 0.3 * sum(roles.values()) else \
                max(roles, key=roles.get) if roles else "body"
            if role == "italic":
                role = "body"
            out.append({"text": text, "role": role,
                        "roles": roles, "page": page.page_number, "top": row[0]["top"]})
    return out


def _segments(pdf):
    """全書行流（去頁首頁碼）依編號切成各篇。"""
    seg = None
    for pno in range(FIRST_PAGE, LAST_PAGE + 1):
        lines = _lines(pdf.pages[pno - 1])
        for ln in lines:
            t = ln["text"]
            if HEADER.match(t) or re.fullmatch(r"\d{1,3}", t):
                continue
            m = CODE.match(t.replace(" ", ""))
            if m:
                if seg:
                    yield seg
                seg = {"code": t.replace(" ", ""), "page": pno, "lines": []}
                continue
            if seg:
                seg["lines"].append(ln)
    if seg:
        yield seg


_AFFIL_WORD = re.compile(r"大學|學院|研究所|學系|研究院|中心|博物館|動物園|協會|學會|中學|國中|國小|高中|"
                         r"試驗所|管理處|公司|保育|University|Institute|Department|Museum|College|Graduate|"
                         r"School|Laboratory|Center|Centre|Academia")
_EN_AFFIL_START = re.compile(r"\b(?:Department|Institute|Graduate|School|College|Biodiversity|Research|Center|"
                             r"Centre|Laboratory|Museum|National|University|Academia|Faculty|Division)\b")


def _parse(seg) -> dict:
    """題目（InnMing／粗體）→ 作者與單位（DFKai；英文作者用內文字型，以較大行距與摘要分開）→ 摘要。"""
    lines = [ln for ln in seg["lines"] if not C.is_pii_line(ln["text"])]
    title_zh, title_en, people = [], [], []
    k, n = 0, len(lines)
    while k < n:
        ln = lines[k]
        nxt = lines[k + 1] if k + 1 < n else None
        if ln["role"] == "title_zh":
            title_zh.append(ln["text"])
        elif ln["role"] == "bold" and "Keyword" not in ln["text"]:
            title_en.append(ln["text"])
        elif ln["role"] in ("author", "body") and not title_zh and not title_en and nxt and nxt["role"] == "bold":
            title_zh.append(ln["text"])  # 中文題目誤用其他字型（如 B-33、D-06）
        elif title_en and set(ln["roles"]) <= {"italic", "bold"} and ln["top"] - lines[k - 1]["top"] < 15:
            title_en.append(ln["text"])
        else:
            break
        k += 1
    auth, auth_en, affil = [], [], []
    while k < n:
        t = lines[k]["text"]
        kind = _people_kind(lines[k], bool(auth or auth_en), bool(affil))
        if not kind:
            break
        {"auth": auth, "auth_en": auth_en, "affil": affil}[kind].append(t)
        k += 1
    rest = lines[k:]
    body, kw_zh, kw_en, state = [], [], [], "body"
    for ln in rest:
        t = ln["text"]
        if re.match(r"^\s*[:：]?\s*Key\s*-?\s*words?", t, re.I) or (ln["role"] == "bold" and "Keyword" in t):
            state = "kw"
            kw_zh.append(re.sub(r"(?i)^.*?key\s*-?\s*words?\s*[:：]?\s*", "", t))
            continue
        (kw_en if state == "kw" else body).append(t)
    # 只有英文關鍵字時，「Keywords:」那一行就是英文
    if kw_zh and not C.N.has_cjk(" ".join(kw_zh)):
        kw_en = kw_zh + kw_en
        kw_zh = []
    return {"title_zh": title_zh, "title_en": title_en, "auth": auth, "auth_en": auth_en, "affil": affil,
            "body": body, "kw_zh": kw_zh, "kw_en": kw_en}


_NAME = r"[A-Z][A-Za-z.\-’' ]{1,40}?\s*[\d,\s*#]*"
_NAMES = re.compile(rf"^{_NAME}(?:(?:[,、]|\band\b|&)\s*{_NAME})*$")
_PROSE = re.compile(r"\b(the|is|are|was|were|to|for|with|that|this|we|our)\b|[。，]")


def _people_kind(ln, have_auth, have_affil):
    t, role = ln["text"], ln["role"]
    if "Keyword" in t:
        return None
    if role == "author":
        if not have_auth:
            return "auth"
        if not have_affil and not re.match(r"^\d", t) and not _AFFIL_WORD.search(t) and "、" in t:
            return "auth"
        return "affil"
    if role not in ("body", "italic"):
        return None
    if not have_affil and _NAMES.match(t) and not _PROSE.search(t) and not _AFFIL_WORD.search(t):
        return "auth_en" if have_auth else "auth"
    # 中文單位一律以標楷體（author 字型）排版；內文字型的單位行只會是英文
    if (re.match(r"^\d+\s*[A-Z]", t) or _AFFIL_WORD.search(t)) and len(t) < 150 and not C.N.has_cjk(t) \
            and not re.search(r"[。，]", t) and not re.search(r"\. [A-Z]", t):
        return "affil"
    return None


def _split_auth_affil(auth_lines, affil_lines):
    """作者行有時與單位黏在同一行（無編號時：「魏湘蓉*、楊曼妙 國立中興大學昆蟲學系」）。"""
    a = " ".join(auth_lines)
    a = re.sub(r"\s+", " ", a).strip()
    extra = []
    if not affil_lines and not C.N.has_cjk(a):
        m = _EN_AFFIL_START.search(a)
        if m and m.start() > 0:
            return a[:m.start()].strip(" ,"), [a[m.start():]]
    m = re.search(r"\s(\S*(?:" + _AFFIL_WORD.pattern + r").*)$", a)
    if m and not affil_lines:
        extra = [m.group(1)]
        a = a[:m.start()]
    return a, [*extra, *affil_lines]


def _affils(lines) -> list[str]:
    s = " ".join(lines)
    s = C.N.fold_compat(s) if hasattr(C, "N") else s
    # 「1 國立中山大學生物科學系、2 國立陽明大學…、3 溪浦國中」
    parts = re.split(r"[、,，;；]\s*(?=\d)|\s+(?=\d\s*[^\d,\s])", s)
    if len(parts) == 1:
        parts = re.split(r"[、；;]", s)
    return C.split_affiliations([p.strip() for p in parts if p.strip()])


def _en_fix(s: str) -> str:
    """「Huang, Chen-Yen1, Lin, Hui-Chen1,2」（姓在前）→「Chen-Yen Huang1, Hui-Chen Lin1,2」。"""
    if re.match(r"^[A-Z][a-z]+\s*,\s*[A-Z][a-z]+-[A-Za-z]+\s*[\d*]", s or ""):
        s = re.sub(r"([A-Z][a-z]+)\s*,\s*([A-Z][a-z]+-[A-Za-z]+)", r"\2 \1", s)
    return s


def extract(cfg) -> list[dict]:
    import pdfplumber

    path = C.raw_extra(cfg) / str(YEAR) / FILE
    out = []
    with pdfplumber.open(str(path)) as pdf:
        for seg in _segments(pdf):
            p = _parse(seg)
            code = seg["code"]
            m = CODE.match(code)
            auth_lines, en_lines = p["auth"], p["auth_en"]
            if auth_lines and en_lines and not C.N.has_cjk(" ".join(auth_lines)):
                auth_lines, en_lines = auth_lines + en_lines, []
            auth_s, affil_lines = _split_auth_affil(auth_lines, p["affil"])
            auth_s = _en_fix(auth_s)
            authors = C.split_authors(auth_s) if auth_s else []
            title_zh = C.clean_title("".join(p["title_zh"]) if p["title_zh"] else "")
            title_en = C.clean_text(" ".join(p["title_en"]), tai=False) if p["title_en"] else None
            abstract = C.clean_abstract(C.join_lines(p["body"]))
            out.append(C.record(
                code=code,
                type="poster" if m.group(2) else "oral",
                title=title_zh or title_en,
                title_en=title_en if title_zh else None,
                authors=authors,
                authors_en=C.split_authors(_en_fix(" ".join(en_lines))) if en_lines else [],
                affiliations=_affils(affil_lines),
                abstract=abstract,
                keywords=C.split_keywords(" ".join(p["kw_zh"])),
                keywords_en=C.split_keywords(C.join_lines(p["kw_en"])),
                file=FILE,
                page=seg["page"],
            ))
    return out
