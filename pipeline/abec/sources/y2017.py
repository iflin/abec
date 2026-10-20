"""2017：總摘要.pdf（每頁一篇，共 315 篇，議程編號印在頁首或頁尾）。

-1/2017/總摘要.docx 與這份 PDF 內容相同，但 Word 是由 PDF 轉出，題目常被拆成
兩段、重複出現，段落邊界不可靠；PDF 一頁一篇、版面固定，切篇最穩，故以 PDF 為準。

每頁版面（用 pdfplumber 取每行的字級、位置）：
  題目（14pt；中文行、英文行）
  ── 空一段 ──
  作者（置中；中文一行、英文一到兩行）
  ── 空一段 ──
  單位（8pt 上標數字開頭；括號內英文常折行）
  ── 空一段 ──
  摘要（段首縮排）
  關鍵字（Keywords）：中文（English）、…

區塊之間的行距明顯大於行內行距，以「行距 > 1.45 倍正文行距」切區塊。

場次與類型取自 -2/2017/摘要名錄.pdf（目錄）：K = 演講（keynote），
?O = 口頭，?P = 壁報；字母 A–J 為主題分組。
"""

from __future__ import annotations

import re
import statistics
import subprocess
from collections import Counter

from . import common as C
from .. import normalize as N

YEAR = 2017
ABSTRACT_LEVEL = "digital"
# 主總表的 FP12–FP14 在原始檔是 FP13–FP15（原始檔目錄、摘要、Word 一致），
# 依編號對應會配錯，故用題目對應（同題的 AO1/AP1 等依序仍能正確配對）。
MATCH_BY_CODE = False

FILE = "總摘要.pdf"
TOC = "摘要名錄.pdf"
CJK = C.CJK

CODE_RE = re.compile(r"^(?:[A-J][OP]\s?\d{1,2}|K\d{1,2})$")
KW_RE = re.compile(r"^\s*[【\[(（]?\s*(?:關鍵字詞|關鍵字|關鍵詞|key\s*-?\s*words?)", re.I)


# ---------- 目錄：議程編號 → 場次 ----------

def _toc_sessions(path) -> dict:
    txt = subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", str(path), "-"],
                         capture_output=True, check=True).stdout.decode("utf-8", "replace")
    major, topic, out = None, None, {}
    for ln in txt.split("\n"):
        ln = ln.lstrip("\f")
        s = ln.strip()
        m = re.match(r"^【(.+?)】", s)
        if m:
            major, topic = m.group(1), None
            continue
        m = re.match(r"^([A-J])\.\s*(\S+)", s)
        if m and ln.startswith(m.group(1)):
            topic = f"{m.group(1)}. {m.group(2)}"
            continue
        m = re.match(r"^([A-J][OP]\s?\d{1,2}|K\d{1,2})\b", s)
        if m:
            code = m.group(1).replace(" ", "")
            out.setdefault(code, "／".join(x for x in (major, topic) if x))
    return out


# ---------- 讀頁 ----------

def _pages(path):
    import pdfplumber
    pages = []
    with pdfplumber.open(str(path)) as pdf:
        for p in pdf.pages:
            ls = []
            for l in p.extract_text_lines():
                sizes = Counter(round(c["size"]) for c in l["chars"] if c["text"].strip())
                ls.append({"x0": l["x0"], "top": l["top"], "text": l["text"].strip(),
                           "size": sizes.most_common(1)[0][0] if sizes else 12})
            pages.append(ls)
    return pages


def _is_latin(s: str) -> bool:
    return not N.has_cjk(s)


# ---------- 欄位 ----------

def _fix_affil_idx(authors, n_aff):
    """「楊乃璇12*」→ 單位 [1, 2]（上標 12 是兩個編號）。"""
    for a in authors:
        new = []
        for k in a["affil"]:
            if n_aff and k > n_aff and len(str(k)) > 1 and all(1 <= int(d) <= n_aff for d in str(k)):
                new += [int(d) for d in str(k)]
            else:
                new.append(k)
        a["affil"] = new
    return authors


def _authors(lines):
    s = " ".join(lines)
    s = re.sub(r"[‧·]", "、", s)
    if not N.has_cjk(s):
        s = re.sub(r"(?<=[\d*])and\b", " and", s)
        s = re.sub(r"\b([A-Z]{2,}),\s+(?=[A-Z][a-z])", r"\1 ", s)            # 「YAN, Chiuan-You」                       # 「Hsiao1and」
        s = re.sub(r"(?<=[a-z])(\d[\d,]*\*?|\*)\s+(?=[A-Z][a-z])", r"\1, ", s)  # 「Sung2 Wen-Chi」漏逗號
    out = C.split_authors(s)
    for a in out:
        a["name"] = C.clean_text(a["name"], tai=False).strip(" ,，、")
    return [a for a in out if a["name"]]


def _paren_balance(s: str) -> int:
    return s.count("（") + s.count("(") - s.count("）") - s.count(")")


def _affiliations(lines):
    items = []  # [[num or None, text]]
    pending = None
    for ln in lines:
        t = ln.strip()
        if not t or C.is_pii_line(t) or re.fullmatch(r"[*＊#※\s]+", t):
            continue
        if re.fullmatch(r"\d{1,2}", t):
            pending = t
            continue
        if pending:
            t = f"{pending} {t}"
            pending = None
        m = re.match(r"^(.*[）)])\s*(\d{1,2})$", t)
        if m:  # 「…Natural Science）4」：下一個單位的編號掛在行尾
            t, pending = m.group(1), m.group(2)
        m = re.match(r"^(\d{1,2})\s*(?=\D)(.*)$", N.fold_compat(t))
        if m and not re.match(r"^\d{3,}", t):
            items.append([int(m.group(1)), m.group(2).strip()])
        elif items and (_paren_balance(items[-1][1]) > 0 or items[-1][1].endswith((",", "，", "/", "、"))
                        or re.match(r"^[a-z)）(（]", t)):
            items[-1][1] = C.join_lines([items[-1][1], t])
        elif items and _is_latin(t) and _is_latin(items[-1][1]) and len(items[-1][1]) > 55:
            items[-1][1] = C.join_lines([items[-1][1], t])
        else:
            items.append([None, t])
    # 全形數字的第二個單位黏在同一行：「…Columbia３中國醫藥大學…」
    split = []
    for k, v in items:
        parts = re.split(r"(?:(?<=[）)])\s*([1-9])\s*|(?<=[^\d\s])\s*([１-９]))(?=[" + CJK + r"A-Z])", v)
        parts = [p for p in parts if p is not None] if len(parts) > 1 else parts
        split.append([k, parts[0]])
        for i in range(1, len(parts), 2):
            split.append([int(N.fold_compat(parts[i])), parts[i + 1]])
    out = []
    for k, v in split:
        v = C.strip_pii(v)
        out.append(f"{k} {v}" if k is not None else v)
    return C.split_affiliations(out) if any(k is not None for k, _ in split) else \
        [C.clean_text(re.sub(r"\s*[,，]?\s*\d{3,5}\s*[,，]?\s*$", "", C.strip_pii(v))) for _, v in split]


def _split_top(s: str, seps: str):
    """依分隔符切開，但不切括號內。"""
    out, cur, depth = [], "", 0
    for ch in s:
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth = max(depth - 1, 0)
        if ch in seps and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def _keywords(text: str):
    s = N.fold_compat(text).translate(N.VARIANTS)
    for _ in range(2):  # 「關鍵詞：關鍵字：…」重複標籤
        s = re.sub(r"^\s*[【\[(（]?\s*(?:關鍵字詞|關鍵字|關鍵詞)?\s*[(（]?\s*(?:key\s*-?\s*words?)?\s*[)）】\]]?\s*[:：]?\s*",
                   "", s, flags=re.I).strip()
    zh, en = [], []
    seps = "、，,；;" if N.has_cjk(s) else ",;，；、"
    for item in _split_top(s, seps):
        item = N.clean_space(item).strip(" .。:：")
        if not item:
            continue
        m = re.match(r"^(.*?[" + CJK + r"].*?)\s*[（(]\s*(.+?)\s*[)）]$", item)
        if m and not N.has_cjk(m.group(2)):
            zh.append(C.clean_text(m.group(1)))
            en.append(C.clean_text(m.group(2), tai=False))
        else:
            zh.append(C.clean_text(item))
    return [k for k in zh if k and len(k) < 80], [k for k in en if k and len(k) < 80]


def _abstract(paras):
    """段落 list → (abstract, abstract_en)。中英兩種都有時分開。"""
    texts = [p for p in paras if p.strip()]
    if not texts:
        return None, None
    zh = [p for p in texts if len(re.findall(f"[{CJK}]", p)) > 0.2 * len(p)]
    en = [p for p in texts if p not in zh]
    if zh and en and sum(len(p) for p in en) > 200:
        return C.clean_abstract("\n".join(zh)), C.clean_abstract("\n".join(en))
    return C.clean_abstract("\n".join(texts)), None


_AFFIL_KW = re.compile(r"大學|學院|研究|University|Institute|Department|Dept|College|School|Academ|中心|Center|Centre|"
                       r"博物館|Museum|協會|學會|Association|Society|基金會|Foundation|署|局|處|Bureau|Council|"
                       r"公司|Co\\.|Ltd|動物園|Zoo|系|所|Lab|Program|Station|保育|政府|Government|Division", re.I)


def _zh_author_split(t: str):
    """中文作者行 → (中文部分, 同一行接著的英文作者或 None)；不是作者行回傳 None。"""
    s = N.fold_compat(t).replace("\u3000", " ").strip()
    # 「吳瑞梹 1*、李美慧2 Jui-Pin Wu1 and Mei-Hui Li2」：中英文作者擠在同一行
    m = re.match(rf"^(.*[{CJK}][\d,*＊#※\s]*)\s+([A-Z][A-Za-z\-]+.*)$", s)
    zh, en = (m.group(1), m.group(2)) if m and not N.has_cjk(m.group(2)) else (s, None)
    # 上標編號「1,2,3*」先拿掉，免得逗號被當成作者分隔
    zh_s = re.sub(r"(?<=[^\d\s,，、])\s*\d{1,2}(?:\s*[,，]\s*\d{1,2})*\s*[*＊#※]?", "", zh)
    toks = [x for x in re.split(r"[、，,‧·;；]", zh_s) if x.strip(" *＊#※0123456789")]
    if not toks:
        return None
    n_cjk = 0
    for tok in toks:
        core = re.sub(r"[\d*＊#※\s]", "", tok)
        if re.fullmatch(f"[{CJK}々ぁ-んァ-ヶ]{{2,6}}", core):
            n_cjk += 1
        elif re.fullmatch(r"[A-Za-z.\-]+(?:\s+[A-Za-z.\-]+){0,3}", tok.strip(" *＊0123456789")) and tok.strip():
            continue
        else:
            return None
    return (zh, en) if n_cjk else None


def _is_affil_block(lines, left) -> bool:
    if not lines:
        return False
    if any("。" in l["text"] for l in lines):
        return False
    if 15 <= lines[0]["x0"] - left <= 45 and not re.match(r"^\d", lines[0]["text"]):
        return False
    return bool(_AFFIL_KW.search(lines[0]["text"])) or bool(re.match(r"^\d", lines[0]["text"]))


def _parse_page(ls, pno):
    code = None
    body = []
    for l in ls:
        t = l["text"].replace(" ", "")
        if CODE_RE.match(t):
            # 頁上偶有第二個殘留編號（K13、K8 頁上的「GO1」），以第一個為準
            code = code or t
            continue
        if re.fullmatch(r"\d{1,3}", t) and not body:
            continue  # 頁首殘留的頁碼
        body.append(l)
    if not code or not body:
        return None

    gaps_all = [body[j + 1]["top"] - body[j]["top"] for j in range(len(body) - 1)]
    pitch = statistics.median([g for g in gaps_all if 8 < g < 40] or [18])
    left = min(l["x0"] for l in body)

    def indented(l):
        return 15 <= l["x0"] - left <= 45

    def affil_start(l):
        t = l["text"]
        return bool(re.match(r"^\d{1,2}\s*\D", t)) or (l["size"] < 13.5 and bool(_AFFIL_KW.search(t))
                                                       and not re.search(r"\d\*?\s*(,|and\b)", t))

    # 1) 作者起點：第一個中文作者行；沒有時（英文作者）取第一個單位行的前一行
    ai, inline_en = None, None
    for j, l in enumerate(body[:12]):
        if j == 0 or l["size"] >= 13.5:
            continue
        r = _zh_author_split(l["text"])
        if r:
            ai, inline_en = j, r[1]
            body[j] = dict(l, text=r[0])
            break
    if ai is None:
        f = next((j for j, l in enumerate(body[:12]) if j >= 2 and affil_start(l)), None)
        if f is not None:
            ai = f - 1
            # 英文作者折行：往回接上同樣帶上標編號／星號的行
            while ai >= 2 and body[ai - 1]["size"] < 13.5 and (
                    body[ai - 1]["text"].rstrip().endswith(",")
                    or re.search(r"[a-zšž]\d|[a-z]\*", body[ai - 1]["text"])):
                ai -= 1
        else:
            ai = 0
            while ai < len(body) and body[ai]["size"] >= 13:
                ai += 1
            ai = max(ai, 1)
    tl = [l["text"] for l in body[:ai]]
    zh_t = [t for t in tl if N.has_cjk(t)]
    en_t = [t for t in tl if not N.has_cjk(t)]

    # 2) 作者：作者起點行＋之後的英文作者行（最多 3 行）
    j = ai + 1
    while j < len(body) and j <= ai + 2 and N.has_cjk(body[j]["text"]) and _zh_author_split(body[j]["text"]) \
            and not _zh_author_split(body[j]["text"])[1]:
        j += 1  # 中文作者折成兩行
    j0 = j
    while j < len(body) and j <= j0 + 2 and not N.has_cjk(body[j]["text"]) and not affil_start(body[j]) \
            and "。" not in body[j]["text"] and body[j]["top"] - body[j - 1]["top"] < 2.2 * pitch:
        j += 1
    auth = body[ai:j]
    # 3) 單位：到摘要第一行（段首縮排、或含句號）為止
    k = j
    while k < len(body) and k < j + 14 and not indented(body[k]) \
            and not (k > j and body[k]["top"] - body[k - 1]["top"] > 1.6 * pitch and not affil_start(body[k])) \
            and ("。" not in body[k]["text"] or affil_start(body[k])) \
            and not KW_RE.match(body[k]["text"]):
        k += 1
    if k >= len(body) or k == j + 14 or KW_RE.match(body[k]["text"] if k < len(body) else ""):
        # 找不到縮排的摘要首行：退回以行距切區塊
        k = j
        while k < len(body) and (k == j or body[k]["top"] - body[k - 1]["top"] <= 1.45 * pitch) and k < j + 10:
            k += 1
    aff = body[j:k]
    if aff and not (affil_start(aff[0]) or _AFFIL_KW.search(aff[0]["text"])):
        aff, k = [], j
    abs_blocks = [body[k:]]
    abs_lines = [l for b in abs_blocks for l in b]
    kw_text = None
    for j, l in enumerate(abs_lines):
        if KW_RE.match(l["text"]):
            kw_text = C.join_lines([x["text"] for x in abs_lines[j:] if not C.is_pii_line(x["text"])])
            abs_lines = abs_lines[:j]
            break
    paras, cur, prev = [], [], None
    for l in abs_lines:
        t = l["text"]
        if C.is_pii_line(t) or re.fullmatch(r"[*＊\s]+", t):
            continue
        new_para = prev is not None and (15 <= l["x0"] - left <= 45 or l["top"] - prev > 1.45 * pitch)
        if new_para and cur:
            paras.append(C.join_lines(cur))
            cur = []
        cur.append(t)
        prev = l["top"]
    if cur:
        paras.append(C.join_lines(cur))
    abstract, abstract_en = _abstract(paras)

    at = [l["text"] for l in auth]
    zh_a = [t for t in at if N.has_cjk(t)]
    en_a = [t for t in at if not N.has_cjk(t) and not re.fullmatch(r"[\d,*\s]+", t)]
    if inline_en:
        en_a = [inline_en] + en_a
    return {"code": code, "zh_t": zh_t, "en_t": en_t, "authors": _authors(zh_a) if zh_a else [],
            "authors_en": _authors(en_a) if en_a else [], "affil": _affiliations([l["text"] for l in aff]),
            "abstract": abstract, "abstract_en": abstract_en,
            "kw": _keywords(kw_text) if kw_text else ([], []), "page": pno}


def extract(cfg) -> list[dict]:
    base = C.raw_main(cfg) / "2017"
    sessions = _toc_sessions(base / TOC)
    out = []
    for pno, ls in enumerate(_pages(base / FILE), 1):
        r = _parse_page(ls, pno)
        if not r:
            continue
        zh_title = C.clean_title(C.join_lines(r["zh_t"])) if r["zh_t"] else None
        en_title = C.clean_title(" ".join(r["en_t"])) if r["en_t"] else None
        authors, authors_en = r["authors"], r["authors_en"]
        if not authors:
            authors, authors_en = authors_en, []
        n = len(r["affil"])
        _fix_affil_idx(authors, n)
        _fix_affil_idx(authors_en, n)
        code = r["code"]
        typ = "keynote" if code.startswith("K") else ("oral" if code[1] == "O" else "poster")
        kz, ke = r["kw"]
        sess = sessions.get(code)
        if not sess:  # 目錄漏列（GP5）：沿用同組前一號的場次
            m = re.match(r"^(\D+)(\d+)$", code)
            sess = sessions.get(f"{m.group(1)}{int(m.group(2)) - 1}") if m else None
        out.append(C.record(
            code=code, type=typ, session=sess,
            title=zh_title or en_title, title_en=en_title if zh_title else None,
            authors=authors, authors_en=authors_en, affiliations=r["affil"],
            abstract=r["abstract"], abstract_en=r["abstract_en"],
            keywords=kz, keywords_en=ke, file=FILE, page=pno))
    return out
