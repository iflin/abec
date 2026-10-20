"""2011：2011-論文集_OCR.docx（PDF 文字層是亂碼，只用 OCR 版）。

兩階段：
  骨架：2011-題目.xlsx（編號、組別、形式、題目），用來決定 OCR 檔中題目占幾行、
        題目與作者黏在同一行時從哪裡切開。
  內容：OCR 檔中每篇以「OA-01」這類編號行開頭：題目（1–3 行）／作者（常與單位同一行）／
        單位續行／摘要／關鍵字。專題演講與開幕演說另外處理。
OCR 檔沒有頁碼，page 用段落序號 "¶n"。
"""

from __future__ import annotations

import difflib
import re

from . import common as C
from .. import normalize as N

YEAR = 2011
ABSTRACT_LEVEL = "ocr"

FILE = "2011-論文集_OCR.docx"
XLSX = "2011-題目.xlsx"
CJK = C.CJK

CODE_RE = re.compile(r"^([OP0])([A-K])\s*[-－]\s*(\d{2})$")
KW_RE = re.compile(r"^\s*(關[鍵键]字|關[鍵键]詞|key\s*-?\s*words?)\s*[:：;；]?", re.I)
KEYNOTE_RE = re.compile(r"^(開幕演說|專題演講)")


def _tkey(s):
    return re.sub(r"[\s\W_]+", "", s or "").lower()


def _ratio(a, b):
    return difflib.SequenceMatcher(None, _tkey(a), _tkey(b), autojunk=False).ratio()


# ---------- 骨架 ----------

def _skeleton(cfg):
    import openpyxl

    wb = openpyxl.load_workbook(C.raw_main(cfg) / "2011" / XLSX, read_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h).strip() if h else "" for h in rows[0]]
    ix = {h: i for i, h in enumerate(head)}
    out = []
    for n, r in enumerate(rows[1:], start=2):
        if not r or not r[ix["年"]]:
            continue
        g = lambda k: (str(r[ix[k]]).strip() if r[ix[k]] is not None else None)
        out.append({"code": g("編號"), "form": g("形式"), "session": g("組別"), "title": g("題目"),
                    "authors": g("作者"), "affil": g("單位"), "row": n})
    return out


# ---------- 作者／單位 ----------

_EN_AFFIL = re.compile(
    r"\s(?=\d?\s?(?:Department|Dept|Institute|Graduate|National|School|College|Division|Center|Centre|"
    r"Laboratory|Faculty|Museum|Endemic|Academia|Program|Taiwan Forestry|Bureau|Council|Fisheries|"
    r"Agricultural|Biodiversity Research|Research Center|Wildlife|University of)\b)")


def _split_author_affil(s: str):
    """作者行 → (作者字串, 單位字串或 "")。"""
    if re.match(f"^[{CJK}]", s):
        # 中文作者：第一個「前面不是頓號／逗號」且後面接編號或文字的空白
        for m in re.finditer(r"(?<=[^、,，\s])\s+(?=\d?[A-Za-z" + CJK + r"])", s):
            left = s[:m.start()]
            right = s[m.end():]
            # 左邊要像作者清單（含中文名），右邊夠長才算單位；右邊還有頓號且不以編號開頭的是作者
            if len(_tkey(right)) >= 4 and re.search(f"[{CJK}]{{2}}", left) \
                    and ("、" not in right or re.match(r"\d", right)):
                return left, right
        return s, ""
    m = _EN_AFFIL.search(s) or re.search(r"\s(?=\d?\s?[" + CJK + "])", s)
    if m:
        return s[:m.start()], s[m.end():]
    return s, ""


def _clean_cjk_authors(s: str) -> str:
    """OCR 雜訊：上標「1*」常被認成 ”，「1,」被認成 I’。只修這些上標，其餘雜訊符號去掉。"""
    s = re.sub(f"(?<=[{CJK}])['’\\\\](?=[{CJK}])", "、", s)
    s = re.sub(f"(?<=[{CJK}])[Il][’'，,](?=\\d)", "1,", s)
    s = re.sub(f"(?<=[{CJK}])[Il](?=[，,、]|$)", "1", s)
    numbered = bool(re.search(r"\d", s))
    s = re.sub(f"(?<=[{CJK}])[”“]", "1*" if numbered else "*", s)
    # 名字直接黏在上一位的上標後面：「周偉融*1,2方力行3」
    s = re.sub(f"(?<=[0-9*＊#])(?=[{CJK}])", "、", s)
    s = re.sub(f"(?<=[{CJK}])-|-(?=[{CJK}])", "", s)
    s = re.sub(r"[”“'’^!•■\\]", "", s)
    return s


def _clean_en_authors(s: str) -> str:
    s = re.sub(r"[’‘']\s", ", ", s)
    s = re.sub(r"\s+-\s*(?=[A-Z])", "-", s)
    s = re.sub(r"\s*!", "1", s)
    return s


def _affiliations(s: str) -> list[str]:
    if not s:
        return []
    s = C.strip_pii(s)
    parts = re.split(r"\s*[；;]\s*|\s*、\s*(?=\d)|\s+(?=[1-9][A-Za-z" + CJK + r"])|\s+(?=[1-9]\s[A-Z])", s)
    parts = [p.strip(" ,，.;；") for p in parts if p and p.strip(" ,，.;；")]
    return C.split_affiliations(parts)


# ---------- 摘要 ----------

def _join_paras(lines: list[str]) -> str:
    """OCR 段落：上一段沒有以句號結束、下一段又不是新段落時接回去。"""
    paras: list[str] = []
    for s in lines:
        s0 = s.strip()
        if not s0:
            continue
        if paras and (not re.search(r"[。.!?！？]\s*$", paras[-1]) or s.startswith(" ")
                      or re.match(r"[a-z(（,，、)]", s0)):
            paras[-1] = C.join_lines([paras[-1], s0])
        else:
            paras.append(C.join_lines([s0]))
    return "\n".join(paras)


def _pii(s):
    # common.is_pii_line 會把含 "address" 等字的整段摘要丟掉；長段落只靠 clean_abstract 去 email／電話
    return C.is_pii_line(s) and (bool(C.EMAIL.search(s)) or len(s) < 120)


def _is_en(s):
    return not N.has_cjk(s)


# ---------- 一般篇目 ----------

def _parse_block(lines, sk):
    """lines: [(¶, text)]（編號行之後到下一個編號行之前）。"""
    texts = [t for _, t in lines]
    # 1. 題目：跟骨架題目比對，決定占幾行、最後一行切在哪裡
    best = (-1.0, 1, None)
    xt = sk["title"] if sk else None
    for n in range(1, min(3, len(texts)) + 1):
        head = " ".join(texts[:n - 1])
        last = texts[n - 1]
        cuts = [len(last)] + [m.start() for m in re.finditer(r"\s+", last)]
        for c in cuts:
            cand = (head + " " + last[:c]).strip()
            sc = _ratio(cand, xt) if xt else (1.0 if n == 1 and c == len(last) else 0)
            if c == len(last):
                sc += 0.001  # 平手時偏好整行
            if sc > best[0]:
                best = (sc, n, c)
    sc, n, c = best
    if xt and sc < 0.5:
        # 骨架題目和原始檔差太多（例如題目表寫英文題目）：題目取第一行
        n, c = 1, len(texts[0])
    title = " ".join(texts[:n - 1] + [texts[n - 1][:c]]).strip()
    rest = texts[n - 1][c:].strip()
    i = n
    if not rest and i < len(texts):
        rest = texts[i]
        i += 1
    # 2. 作者與單位
    auth_s, affil_s = _split_author_affil(rest)
    if not affil_s and i < len(texts):
        # 作者清單折到下一行：「…, Y. J.」「Chen7, Y. N. Jiang1 1Department …」
        l2, r2 = _split_author_affil(texts[i])
        same = bool(re.match(f"^[{CJK}]", rest)) == bool(re.match(f"^[{CJK}]", texts[i]))
        if l2 and r2 and len(l2) < 100 and same:
            auth_s, affil_s = rest + " " + l2, r2
            i += 1
    affil_parts = [affil_s] if affil_s else []
    if not affil_s and i < len(texts) and len(texts[i]) < 120 and "。" not in texts[i] \
            and not KW_RE.match(texts[i]):
        affil_parts.append(texts[i])
        i += 1
    while i < len(texts):
        t = texts[i].strip()
        if (re.match(r"^\d\s?[A-Za-z" + CJK + r"]", t) and len(t) < 200 and "。" not in t and "，" not in t) \
                or (_is_en(t) and _is_en(auth_s) and len(t) < 70 and not t.endswith(".") and not KW_RE.match(t)) \
                or (_is_en(t) and len(t) < 25 and not KW_RE.match(t)) \
                or (N.has_cjk(t) and len(t) < 20 and not re.search(r"[，。：:]", t) and not KW_RE.match(t)):
            if affil_parts and not re.match(r"^\d", t):
                affil_parts[-1] = C.join_lines([affil_parts[-1], t])
            else:
                affil_parts.append(t)
            i += 1
        else:
            break
    # 3. 摘要與關鍵字
    body, kw = [], []
    for t in texts[i:]:
        if KW_RE.match(t) or (kw and len(t) < 40):
            kw.append(t.strip())
        elif not kw:
            if not _pii(t):
                body.append(t)
    kw_s = KW_RE.sub("", " ".join(kw)) if kw else ""
    if kw_s and not N.has_cjk(kw_s):
        kw_s = re.sub(r"[’‘]\s", ", ", kw_s)
    kws = C.split_keywords(kw_s) if kw_s else []
    abstract = C.clean_abstract(_join_paras(body))
    if _is_en(auth_s):
        authors = C.split_authors(_clean_en_authors(auth_s))
    else:
        authors = C.split_authors(_clean_cjk_authors(auth_s))
    rec = dict(title=C.clean_title(title), authors=authors,
               affiliations=_affiliations(" ; ".join(affil_parts)))
    # 每篇只有一種語言的摘要 → 一律放 abstract／keywords（唯一語言）
    rec["abstract"] = abstract
    rec["keywords"] = kws
    return rec


# ---------- 專題演講 ----------

def _parse_keynote(lines, marker, skels):
    texts = [t for _, t in lines]
    # 題目行可能黏著講者名字
    t0 = texts[0]
    m = re.match(f"^(.*\\S)\\s+([{CJK}]{{2,4}})$", t0)
    i = 1
    if m:
        title, author = m.group(1), m.group(2)
    else:
        title, author = t0, texts[1]
        i = 2
    affil = texts[i]
    i += 1
    zh, en = [], []
    tgt = zh
    title_en = author_en = affil_en = None
    j = i
    while j < len(texts):
        t = texts[j]
        if tgt is zh and _is_en(t) and len(t) < 100 and j + 1 < len(texts) and len(texts[j + 1]) < 40:
            title_en, author_en = t, texts[j + 1]
            affil_en = texts[j + 2] if j + 2 < len(texts) else None
            tgt = en
            j += 3
            continue
        tgt.append(t)
        j += 1
    sk = max(skels, key=lambda s: _ratio(title, s["title"])) if skels else None
    rec = dict(
        type="keynote", session="開幕演說" if marker.startswith("開幕") else "專題演講",
        title=C.clean_title(title), title_en=C.clean_title(title_en) if title_en else None,
        authors=C.split_authors(author),
        authors_en=C.split_authors(re.sub(r"^(Dr|Prof)\.\s*", "", author_en)) if author_en else [],
        affiliations=C.split_affiliations([a for a in (affil, affil_en) if a]),
        abstract=C.clean_abstract(_join_paras(zh)),
        abstract_en=C.clean_abstract(_join_paras(en)) if en else None,
    )
    if sk and _ratio(title, sk["title"]) < 0.5:
        sk = None
    return rec, sk


# ---------- 主程式 ----------

def extract(cfg) -> list[dict]:
    path = C.raw_main(cfg) / "2011" / FILE
    paras = C.docx_paragraphs(path)
    skels = _skeleton(cfg)
    by_code = {s["code"]: s for s in skels if s["code"]}

    # 目錄：OA → 主題名稱（中文目錄在「生钤科學」之後）
    sessions = {}
    for k in range(len(paras) - 1):
        a = paras[k].strip().replace("0", "O")
        if re.fullmatch(r"[OP][A-K]", a) and N.has_cjk(paras[k + 1]):
            sessions[a] = re.sub(r"^主題[一二三四五六七八九十]+、", "", paras[k + 1].strip())
    # 正文範圍：第一個「開幕演說」到「作者索引」
    start = next(k for k, p in enumerate(paras) if p.strip() == "開幕演說")
    end = next(k for k in range(start, len(paras)) if paras[k].strip() == "作者索引")

    blocks = []  # (kind, key, ¶, lines)
    cur = None
    for k in range(start, end):
        t = paras[k].replace("\xa0", " ").rstrip()
        if not t.strip():
            continue
        m = CODE_RE.match(t.strip())
        if m:
            code = ("O" if m.group(1) in "O0" else "P") + m.group(2) + m.group(3)
            cur = ["code", code, k, []]
            blocks.append(cur)
        elif KEYNOTE_RE.match(t.strip()) and len(t.strip()) < 12:
            cur = ["keynote", t.strip(), k, []]
            blocks.append(cur)
        elif cur:
            cur[3].append((k, t))

    out, seen = [], set()
    keynote_sk = [s for s in skels if not s["code"]]
    for kind, key, k, lines in blocks:
        if not lines:
            continue
        if kind == "keynote":
            rec, sk = _parse_keynote(lines, key, keynote_sk)
            out.append(C.record(**rec, file=FILE, page=f"¶{lines[0][0]}"))
            continue
        sk = by_code.get(key)
        rec = _parse_block(lines, sk)
        typ = "oral" if key[0] == "O" else "poster"
        sess = C.clean_text(sessions.get(key[:2]) or (sk["session"] if sk else "")) or None
        seen.add(key)
        out.append(C.record(code=key, type=typ, session=sess, **rec, file=FILE, page=f"¶{lines[0][0]}"))
    # OCR 檔缺的篇目：用題目表補（只有題目、作者、單位）
    for s in skels:
        if s["code"] and s["code"] not in seen:
            out.append(C.record(
                code=s["code"], type="oral" if s["code"][0] == "O" else "poster",
                session=sessions.get(s["code"][:2]) or s["session"], title=C.clean_title(s["title"]),
                authors=C.split_authors(re.sub(r"\d+\.", "", s["authors"] or "")),
                file=XLSX, page=None))
    return out
