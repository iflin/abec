"""2012：2012摘要集_OCR.docx（PDF 中文字型壞掉，只用 OCR 版；品質佳但有少量簡體字與雜訊）。

結構與 2011 相同：每篇以「O1-01」「P3-12」「OF-01」這類編號行開頭，接題目（1–3 行）、
作者（# 為報告者，常與單位同一行）、單位續行、摘要、關鍵字。沒有題目表可當骨架，
題目與作者的分界改用「作者行」特徵判斷（# 記號、頓號分隔的人名、英文名後括號中文名）。

OCR 漏掉的編號：
  - 編號行只剩數字（「14」）→ 依前一篇的組別補字首；
  - 編號黏在上一篇關鍵字行尾（「…毛細管電泳 P6-19」）→ 拆開；
  - 編號整行不見：上一篇關鍵字行之後又出現「題目＋作者行」→ 視為下一篇，編號依序推定。
編號以書上印的格式輸出（O1-01、P1-01、OF-01）；O/0 的 OCR 混淆已修正。
"""

from __future__ import annotations

import re

from . import common as C
from .. import normalize as N
from ._ocr2011 import (KW_RE, _affiliations, _clean_cjk_authors, _clean_en_authors, _join_paras, _pii,
                    _split_author_affil)

YEAR = 2012
ABSTRACT_LEVEL = "ocr"

FILE = "2012摘要集_OCR.docx"
CJK = C.CJK

CODE_RE = re.compile(r"^([OP0])\s*([0-9FT])\s*[-－]\s*(\d{1,2})$")
CODE_TAIL = re.compile(r"\s+([OP0][0-9FT]-\d{2})$")
KEYNOTE_RE = re.compile(r"^(開幕演說|專題演講[一二三四五]?)\s*(.*)$")

_NAME = f"[{CJK}]{{2,4}}[0-9,*＊#!IM]*"
_AFFIL_WORD = r"(大學|學院|研究|中心|學會|協會|公司|博物館|動物園|管理處|試驗所|保育|學系|高中|國小|國中|學校|基金會|局|署|部)"


def _is_author_line(t: str) -> bool:
    t = t.strip()
    if not t or KW_RE.match(t):
        return False
    if "#" in t and len(t) < 300:
        return True
    if re.search(f"\\(\\s*[{CJK}]{{2,4}}\\s*[)）yV]", t) or re.search(f"（[{CJK}]{{2,4}}）", t):
        return True
    if re.match(f"^{_NAME}(?:\\s*[、，,]\\s*{_NAME})+(\\s|$)", t):
        return True
    if re.match(f"^{_NAME}\\s+\\S*{_AFFIL_WORD}", t) or re.fullmatch(_NAME, t):
        return True
    if re.match(r"^(?:[A-Z][\w\-]+\.?\s){1,3}[A-Z][\w\-]+\s?[#*\d]", t):
        return True
    return False


_PAREN = f"[(（]\\s*([^()（）]{{0,6}}[{CJK}][^()（）]{{0,6}}?)\\s*(?:[)）yV乂】]|$)"


def _sup_noise(s: str) -> str:
    """上標 1 常被認成 i u ] 】 ! l M：只在名字或 # 後面、分隔符之前替換。"""
    return re.sub(f"(?<=[{CJK}#*)）])[iu\\]】!lM](?=\\s*(?:[、,，]|$|\\d))", "1", s)


def _split_bilingual(auth_s: str):
    """「Tzu-Wei Chan (詹子緯)#1、En-Cheng Yang (楊恩誠)2」→ (中文作者, 英文作者)。
    沒有括號中文名的作者兩邊都用英文名。"""
    s = auth_s
    toks = re.split(r"\s*[、;；]\s*", s) if "、" in s else re.split(r",\s*(?=[A-Z])", s)
    zh, en = [], []
    for tok in toks:
        tok = tok.strip()
        if not tok:
            continue
        m = re.match(f"^(.*?)\\s*{_PAREN}\\s*([0-9,*#!Iiu】\\]M]*)\\s*$", tok)
        if m:
            marks = _sup_noise("x" + m.group(3))[1:] if m.group(3) else ""
            marks = re.sub(r"[^0-9,*#]", "1", marks)
            name_en = m.group(1).strip().rstrip(",")
            en.append(name_en + marks)
            zname = re.sub(r"\s", "", m.group(2))
            # 括號內中文名被 OCR 弄壞（「林1检」）時改用英文名
            zh.append((zname if re.fullmatch(f"[{CJK}]{{2,5}}", zname) else name_en) + marks)
        else:
            en.append(tok)
            zh.append(tok)
    return "、".join(zh), "、".join(en)


def _authors(auth_s: str):
    """回傳 (authors, authors_en)。"""
    if re.search(f"\\(\\s*[{CJK}]{{2,4}}", auth_s) or re.search(f"（[{CJK}]{{2,4}}", auth_s):
        zh, en = _split_bilingual(auth_s)
        za = []
        for t in zh.split("、"):
            za += C.split_authors(_clean_cjk_authors(t) if N.has_cjk(t) else _clean_en_authors(t))
        ea = []
        for t in en.split("、"):
            ea += C.split_authors(_clean_en_authors(re.sub(r",\s*(?=[A-Z][a-z])", " ", t)))
        return za, ea
    if not N.has_cjk(auth_s):
        return C.split_authors(_clean_en_authors(auth_s)), []
    return C.split_authors(_clean_cjk_authors(_sup_noise(auth_s))), []


def _parse_block(texts):
    # 1. 題目：作者行之前的 1–3 行
    k = next((j for j in range(1, min(4, len(texts))) if _is_author_line(texts[j])), None)
    if k is None:
        # 題目與作者同一行：「海水升溫對珊瑚的影響 陳夢妮#1、…」
        for m in re.finditer(r"\s+", texts[0]):
            r = texts[0][m.end():]
            if ("#" in r or "、" in r) and _is_author_line(r):
                texts = [texts[0][:m.start()], r] + texts[1:]
                k = 1
                break
    title_lines = texts[:k] if k else texts[:1]
    i = len(title_lines)
    title = C.join_lines(title_lines)
    rest = texts[i] if i < len(texts) else ""
    i += 1
    # 作者折行：「…、Tzi-Yuan Wang (王」「子元)3」
    while i < len(texts) and (re.search(r"[(（][^)）]*$", rest) or rest.rstrip().endswith(("、", ","))
                              or re.match(f"^[(（][{CJK}]", texts[i])) and len(texts[i]) < 60:
        rest = rest + ("" if re.search(f"[{CJK}(]$", rest) else " ") + texts[i]
        i += 1
    # 2. 作者與單位
    auth_s, affil_s = _split_author_affil(rest)
    affil_parts = [affil_s] if affil_s else []
    if not affil_s and i < len(texts) and len(texts[i]) < 300 and not re.search("[。，]", texts[i]) \
            and not KW_RE.match(texts[i]) and not re.search(r"[A-Za-z]{3,}.*\.\s", texts[i][:200]):
        affil_parts.append(texts[i])
        i += 1
    while i < len(texts):
        t = texts[i].strip()
        if (re.match(r"^\d\s?[A-Za-z" + CJK + r"]", t) and len(t) < 300 and "。" not in t and "，" not in t) \
                or (not N.has_cjk(t) and len(t) < 70 and not t.endswith(".") and not KW_RE.match(t)) \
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
        elif not kw and not _pii(t):
            body.append(t)
    kw_s = KW_RE.sub("", " ".join(kw)).lstrip("•.: ") if kw else ""
    if kw_s and not N.has_cjk(kw_s):
        kw_s = re.sub(r"[’‘]\s", ", ", kw_s)
    authors, authors_en = _authors(auth_s)
    affil_parts = [re.sub(r"(^|[;；]\s*)[!】l](?=[A-Z])", r"\g<1>1", a) for a in affil_parts]
    return dict(title=C.clean_title(title), authors=authors, authors_en=authors_en,
                affiliations=_affiliations(" ; ".join(affil_parts)),
                abstract=C.clean_abstract(_join_paras(body)),
                keywords=C.split_keywords(kw_s) if kw_s else [])


def _parse_keynote(texts, label, glued):
    if glued:
        texts = [glued] + texts
    k = next((j for j in range(1, min(4, len(texts))) if _is_author_line(texts[j])
              or re.match(f"^[{CJK}]{{2,4}}$", texts[j]) or re.search(r"\(\s*[" + CJK + "]", texts[j])), 1)
    title = C.join_lines(texts[:k])
    author = texts[k]
    affil = texts[k + 1] if k + 1 < len(texts) else ""
    body = [t for t in texts[k + 2:] if not _pii(t)]
    authors, authors_en = _authors(author)
    return dict(type="keynote", session=label, title=C.clean_title(title), authors=authors,
                authors_en=authors_en, affiliations=C.split_affiliations([affil]) if affil else [],
                abstract=C.clean_abstract(_join_paras(body)))


def _code(prefix: str, n: int) -> str:
    return f"{prefix}-{n:02d}"


def extract(cfg) -> list[dict]:
    path = C.raw_extra(cfg) / "2012" / FILE
    paras = C.docx_paragraphs(path)

    # 目錄：O1 → 組別（中文目錄「01 ：行爲生態學」）
    sessions = {}
    for p in paras[:140]:
        m = re.match(r"^([OP0])\s*([0-9FT])\s*[:：]\s*(.+)$", p.strip())
        if m:
            key = ("O" if m.group(1) in "O0" else "P") + m.group(2)
            sessions[key] = C.clean_text(m.group(3))
    sessions.setdefault("O7", sessions.get("P7"))
    start = next(k for k, p in enumerate(paras) if p.strip() == "開幕演說")
    end = next(k for k in range(start, len(paras)) if paras[k].strip() == "作者索引")

    # 逐行切篇
    blocks = []  # dict(kind, code, label, glued, k, lines[(¶, text)], inferred)
    cur = None
    prev_prefix, prev_n = None, 0
    for k in range(start, end):
        raw = paras[k].replace("\xa0", " ").strip()
        if not raw:
            continue
        tail = None
        m = CODE_TAIL.search(raw)
        if m and KW_RE.match(raw):
            tail, raw = m.group(1), raw[:m.start()]
        mc = CODE_RE.match(raw)
        mk = KEYNOTE_RE.match(raw)
        if mc:
            prefix = ("O" if mc.group(1) in "O0" else "P") + mc.group(2)
            prev_prefix, prev_n = prefix, int(mc.group(3))
            cur = {"kind": "code", "code": _code(prefix, prev_n), "k": k, "lines": [], "inferred": False}
            blocks.append(cur)
            continue
        if re.fullmatch(r"\d{1,2}", raw) and prev_prefix:
            n = int(raw)
            # 下一個印出來的編號（用來判斷「01」屬於新的組別）
            nxt = next((CODE_RE.match(paras[j].strip()) for j in range(k + 1, min(k + 40, end))
                        if CODE_RE.match(paras[j].strip())), None)
            pfx = None
            if n == prev_n + 1:
                pfx = prev_prefix
            elif nxt and int(nxt.group(3)) == n + 1:
                pfx = ("O" if nxt.group(1) in "O0" else "P") + nxt.group(2)
            if pfx:
                prev_prefix, prev_n = pfx, n
                cur = {"kind": "code", "code": _code(pfx, n), "k": k, "lines": [], "inferred": True}
                blocks.append(cur)
                continue
        if mk and len(raw) < 40 and not any(c in raw for c in "，。"):
            cur = {"kind": "keynote", "label": mk.group(1), "glued": mk.group(2), "k": k, "lines": []}
            blocks.append(cur)
            continue
        if cur is not None:
            cur["lines"].append((k, raw))
        if tail:
            mt = re.match(r"([OP0])([0-9FT])-(\d{2})", tail)
            prev_prefix, prev_n = ("O" if mt.group(1) in "O0" else "P") + mt.group(2), int(mt.group(3))
            cur = {"kind": "code", "code": _code(prev_prefix, prev_n), "k": k, "lines": [], "inferred": False}
            blocks.append(cur)

    # 編號整行不見：關鍵字行之後又出現「題目＋作者行」→ 拆成下一篇
    out_blocks = []
    for b in blocks:
        if b["kind"] != "code":
            out_blocks.append(b)
            continue
        lines = b["lines"]
        cut = None
        for j, (_, t) in enumerate(lines):
            if KW_RE.match(t) and j + 2 < len(lines):
                # 關鍵字續行（短）之後
                jj = j + 1
                while jj < len(lines) and len(lines[jj][1]) < 40 and not _is_author_line(lines[jj][1]) \
                        and jj + 1 < len(lines) and not _is_author_line(lines[jj + 1][1]):
                    jj += 1
                for h in (jj + 1, jj + 2):
                    if h < len(lines) and _is_author_line(lines[h][1]) and not KW_RE.match(lines[jj][1]):
                        cut = jj
                        break
                if cut is not None:
                    break
        out_blocks.append(dict(b, lines=lines[:cut] if cut is not None else lines))
        if cut is not None:
            prefix, n = b["code"].split("-")
            out_blocks.append({"kind": "code", "code": _code(prefix, int(n) + 1), "k": lines[cut][0],
                               "lines": lines[cut:], "inferred": True})
    # 推定的編號若跟後面印出的編號重複，表示推錯：只留題目、不給編號
    printed = {b["code"] for b in out_blocks if b["kind"] == "code" and not b["inferred"]}

    out = []
    for b in out_blocks:
        texts = [t for _, t in b["lines"]]
        if not texts and not b.get("glued"):
            continue
        page = f"¶{b['lines'][0][0] if b['lines'] else b['k']}"
        if b["kind"] == "keynote":
            out.append(C.record(**_parse_keynote(texts, b["label"], b["glued"]), file=FILE, page=page))
            continue
        code = b["code"]
        if b["inferred"] and code in printed:
            code = None
        rec = _parse_block(texts)
        prefix = b["code"].split("-")[0]
        out.append(C.record(code=code, type="oral" if prefix[0] == "O" else "poster",
                            session=sessions.get(prefix), **rec, file=FILE, page=page))
    return out
