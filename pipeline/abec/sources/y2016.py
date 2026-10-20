"""2016：-2/2016 各場次摘要 PDF（主題口頭／海報 O-01–O-15、ESV、林務局 FR、
其他主題海報 P-oth、學生口頭競賽 S-1–S-6、學生海報競賽 PS-1–PS-8）。

-1/2016、-2/2016 的「文字擷取」docx 是同一批 PDF 轉出的文字，內容與錯字都相同，
但失去版面資訊（上標、置中、縮排），故以 PDF 為準。-2/2016/2016-摘要集/ 底下是
同一批 PDF 的複本（md5 相同），略過。

每篇摘要從新的一頁開始，頁首為編號（O-01-1、P-oth-03、S-2-5、PS-4-07、FR-II-3、
O- ESV -2）＋場次名稱；主題演講頁則是場次名稱＋「主題演講」（編號用場次代碼，
如 O-01、ESV，與主總表一致）。摘要跨頁時，下一頁沒有編號，接在前一篇之後。
每份 PDF 前面的封面、場次議程表、「口頭宣讀／海報展示」分隔頁略過。

頁內版面（pdfplumber 取行，y_tolerance=6 讓上標數字併回作者行）：
  題目（中文、英文，置中）→ 作者（上標數字＝單位編號，* ＝通訊作者）→ 單位
  →「*通訊作者：…, email」（個資，丟掉）→ 摘要（首行縮排、右緣對齊）→ 關鍵字。

原 PDF 有 Word 字型對應錯誤造成的錯字（帄＝平、詴＝試、孙＝宇…），docx 版本也一樣；
在這裡依上下文確認過的對照表修正（_FONT_FIX）。

中國生物學會年會（同場合辦）的 2 篇摘要中只有 1 篇有題目，主總表也未收錄；
只收有題目的那篇。議程表.pdf 不是摘要，略過。
"""

from __future__ import annotations

import re
import statistics
from collections import Counter

from . import common as C
from .. import normalize as N
from .y2017 import _AFFIL_KW, _abstract, _authors, _fix_affil_idx, _keywords, _zh_author_split

YEAR = 2016
ABSTRACT_LEVEL = "digital"
STAR = "corresponding"  # 作者名旁 * 是通訊作者（摘要中「*通訊作者：…」），報告者另以議程／主總表為準
CJK = C.CJK

# Word 轉 PDF 的字型對應錯誤（原檔與 docx 皆同；以主總表與上下文確認）
_FONT_FIX = str.maketrans({
    "孚": "守",  # 袁守立（2016 FR-II-1，看原稿確認；全書僅此一處）
    "帄": "平", "帅": "幼", "詴": "試", "孙": "宇", "伓": "仲", "頄": "魚", "腻": "腦",
    "亰": "侵", "亯": "信", "頇": "須", "杒": "杜", "伕": "任", "弻": "弼", "伔": "件",
    "伒": "伏", "亲": "便",
})

CODE_RE = re.compile(r"^(?:(?:O|P)\s*-\s*(?:\d{2}|ESV|oth)\s*-\s*\d{1,2}|S\s*-\s*\d\s*-\s*\d{1,2}|"
                     r"PS\s*-\s*\d\s*-\s*\d{1,2}|FR\s*-\s*I{1,3}\s*-\s*\d)$")
KW_RE = re.compile(r"^\s*[【\[(（]?\s*(?:關鍵字詞|關鍵字|關鍵詞|key\s*-?\s*words?)\s*[】\])）]?\s*[:：]", re.I)
PII_RE = re.compile(r"通訊作者|通信作者|聯絡人|e-?mail|@", re.I)


def _files(base):
    out = []
    for f in sorted(base.rglob("*.pdf")):
        rel = f.relative_to(base).as_posix()
        if rel.startswith("2016-摘要集/") or "議程表" in f.name:
            continue
        out.append(f)
    return out


def _lines(page):
    """逐行取字：一般字以 3pt 容差分行；上標小字（< 0.8 倍）併到它所屬的那一行，
    放在對應的 x 位置（「陳建中1*」）。pdfplumber 直接放大容差會把行距小的兩行併成一行。"""
    chars = [c for c in page.chars if c["text"]]
    if not any(c["text"].strip() for c in chars):
        return []
    big = max(c["size"] for c in chars if c["text"].strip())
    normal, small = [], []
    for c in chars:
        if not c["text"].strip():
            c = dict(c, text=" ")
        (small if c["text"] != " " and c["size"] < 7.5 and c["size"] < 0.8 * big else normal).append(c)
    normal.sort(key=lambda c: (round(c["top"]), c["x0"]))
    rows = []
    for c in normal:
        for r in rows:
            if abs(r["top"] - c["top"]) <= 3 and abs(r["size"] - c["size"]) < 4:
                r["chars"].append(c)
                r["bottom"] = max(r["bottom"], c["bottom"])
                break
        else:
            rows.append({"top": c["top"], "bottom": c["bottom"], "size": c["size"], "chars": [c]})
    for c in small:
        mid = (c["top"] + c["bottom"]) / 2
        best = min(rows, key=lambda r: 0 if r["top"] - 3 <= mid <= r["bottom"] else
                   min(abs(mid - r["top"]), abs(mid - r["bottom"])) + 100)
        if best["top"] - 3 <= mid <= best["bottom"] + 1:
            best["chars"].append(c)
    out = []
    for r in sorted(rows, key=lambda r: r["top"]):
        cs = sorted(r["chars"], key=lambda c: c["x0"])
        txt, prev = "", None
        for c in cs:
            if prev is not None and c["x0"] - prev["x1"] > 0.25 * min(c["size"], prev["size"]) \
                    and not txt.endswith(" ") and c["text"] != " ":
                txt += " "
            if not (c["text"] == " " and txt.endswith(" ")):
                txt += c["text"]
            prev = c
        sizes = Counter(round(c["size"]) for c in cs if c["size"] >= 7.5 and c["text"] != " ")
        vis = [c for c in cs if c["text"] != " "] or cs
        out.append({"x0": vis[0]["x0"], "x1": max(c["x1"] for c in vis), "top": r["top"],
                    "text": txt.translate(_FONT_FIX).strip(),
                    "size": sizes.most_common(1)[0][0] if sizes else 10})
    return out


def _pages(path):
    import pdfplumber
    pages = []
    with pdfplumber.open(str(path)) as pdf:
        for p in pdf.pages:
            ls = [l for l in _lines(p) if l["text"]]
            # 頁尾頁碼
            while ls and re.fullmatch(r"\d{1,3}", ls[-1]["text"]) and ls[-1]["top"] > 0.8 * p.height:
                ls.pop()
            pages.append(ls)
    return pages


def _norm_code(t: str) -> str:
    return re.sub(r"\s+", "", t)


def _file_session_code(name: str):
    m = re.search(r"摘要-(O-\d{2})-", name)
    if m:
        return m.group(1)
    if "ESV" in name:
        return "ESV"
    return None


def _is_latin_name_line(t: str) -> bool:
    """英文作者行：「Shih-Fan Chan1、 I-Ching Chen1,2、…」「Jinny Yang」。"""
    s = N.fold_compat(t)
    toks = [x.strip() for x in re.split(r"[、，,;；]|\band\b", s) if x.strip()]
    toks = [re.sub(r"[\d*＊#※]+$", "", x).strip() for x in toks]
    toks = [x for x in toks if x and not re.fullmatch(r"[\d,*\s]+", x)]
    if not toks or _AFFIL_KW.search(s):
        return False
    for x in toks:
        if not re.fullmatch(r"(?:[A-Z][A-Za-z'’.\-]*|de|van|der|von|la|le)(?:\s+(?:[A-Z][A-Za-z'’.\-]*|de|van|der|von|la|le)){0,4}", x):
            return False
    # 單一個詞組時要像人名（至少兩個字、且有上標或星號，或整行很短）
    if len(toks) == 1:
        return len(toks[0].split()) >= 2 and len(s) < 40
    return True


def _strip_note(t: str) -> str:
    """作者行裡的註記：「（共同第一作者）」「主講人：」。"""
    t = re.sub(r"\s*[(（][^()（）]*(?:作者|author)[^()（）]*[)）]", "", t, flags=re.I)
    t = re.sub(r"(?<=\d)\s*[、.．]\s*(?=\d(?!\d))", ",", t)  # 上標「1、3」「1.2」
    t = re.sub(r"(^|[、，,]\s*)[.．]+(?=\S)", r"\1", t)        # 「、.關永才」
    return re.sub(r"^主講人[:：]\s*", "", t)


def _is_author_line(t: str) -> bool:
    t = _strip_note(t)
    if N.has_cjk(t):
        return bool(_zh_author_split(t))
    return _is_latin_name_line(t)


def _parse(lines, code, session, typ, fname, page):
    """一篇的所有行（已去掉編號、場次行）→ SourceRecord。"""
    if not lines:
        return None
    left = min(l["x0"] for l in lines)
    xs = sorted(l["x1"] for l in lines)
    rmax = xs[int(0.9 * (len(xs) - 1))]

    # 摘要首行：段首縮排、右緣對齊、下一行回到左緣
    def abs_start(j):
        l = lines[j]
        if not (15 <= l["x0"] - left <= 45 and l["x1"] >= rmax - 8):
            return False
        return j + 1 >= len(lines) or lines[j + 1]["x0"] - left <= 3 or KW_RE.match(lines[j + 1]["text"])

    pii = [j for j, l in enumerate(lines[:16]) if PII_RE.search(l["text"])]
    a0 = next((j for j in range(1, min(len(lines), 20)) if abs_start(j)), None)
    if pii and (a0 is None or a0 <= pii[-1]):
        a0 = pii[-1] + 1  # 通訊作者行之後就是摘要
    head = lines[:a0] if a0 is not None else lines[:12]
    body = lines[a0:] if a0 is not None else []

    head = [l for l in head if not PII_RE.search(l["text"]) and not re.fullmatch(r"[*＊\s]+", l["text"])
            and not re.fullmatch(r"主題演講", l["text"])]
    # 作者行
    def author_at(j):
        t = head[j]["text"]
        if not _is_author_line(t):
            return False
        # 中文題目折行的短尾巴（「分析」）不是作者：前一行是幾乎滿版的中文行、本行沒有分隔與上標
        p = head[j - 1]
        if N.has_cjk(t) and N.has_cjk(p["text"]) and not re.search(r"[、，,\d*＊]", t) \
                and p["x1"] - p["x0"] >= 0.8 * (rmax - left):
            return False
        # 英文題目末行像人名（「Jhong-Dou Wetland Park」）：下一行才是真正的作者行
        if not N.has_cjk(t) and not re.search(r"[、，,\d*＊]", t) and j + 1 < len(head) \
                and _is_author_line(head[j + 1]["text"]) and re.search(r"[、，,\d*＊]", head[j + 1]["text"]):
            return False
        return True

    ai = next((j for j in range(1, len(head)) if author_at(j)), None)
    if ai is None:
        ai = len(head)
    tl = [l["text"] for l in head[:ai]]
    pre_aff = []
    # 作者行前一行若是單位（FR-III-1「牛犁社區發展協會」），不是題目的一部分
    if len([t for t in tl if N.has_cjk(t)]) >= 2 and re.search(
            r"(協會|學會|大學|研究所|學系|中心|管理處|林區管理處|局|博物館|公司|基金會)$", tl[-1]):
        pre_aff = [tl.pop()]
    j = ai + 1
    while j < len(head) and j <= ai + 2:
        t = head[j]["text"]
        if re.match(r"^\d{1,2}\s*[.．、]", t) or (_AFFIL_KW.search(t) and not _is_author_line(t)):
            break
        prev = head[j - 1]["text"]
        multi = len([x for x in re.split(r"[、，,]", _strip_note(t)) if x.strip(" *＊0123456789")]) >= 2
        if prev.rstrip().endswith(("、", ",", "，")) or (multi and _is_author_line(t)):
            j += 1
            continue
        break
    auth_lines = [l["text"] for l in head[ai:j]]
    aff_lines = pre_aff + [l["text"] for l in head[j:]]

    zh_t = [t for t in tl if N.has_cjk(t)]
    en_t = [t for t in tl if not N.has_cjk(t)]
    zh_t = [re.sub(r"^\s*[-－]\s*|\s*[-－]\s*$", "", t) for t in zh_t]
    title = C.clean_title(C.join_lines(zh_t)) if zh_t else None
    title_en = C.clean_title(" ".join(en_t)) if en_t else None
    if not title:
        title, title_en = title_en, None
    if not title:
        return None

    a = " ".join(_strip_note(t) for t in auth_lines)
    a = re.sub(r"(?<=[" + CJK + r"]{2})(?:教授|老師|博士|副教授)(?=\s*(?:$|、))", "", a)
    authors = _authors([a]) if a.strip() else []
    affs = _affils(aff_lines)
    _fix_affil_idx(authors, len(affs))

    # 摘要與關鍵字
    kw_zh, kw_en, abs_lines = [], [], []
    k = None
    for i, l in enumerate(body):
        if KW_RE.match(l["text"]):
            k = i
            break
    if k is not None:
        kws = []
        for l in body[k:]:
            if KW_RE.match(l["text"]):
                kws.append([l["text"]])
            elif not PII_RE.search(l["text"]):
                kws[-1].append(l["text"])
        for chunk in kws:
            txt = C.join_lines(chunk)
            z, e = _keywords(txt)
            if N.has_cjk(txt):
                kw_zh += z
                kw_en += e
            else:
                kw_en += z + e
        body = body[:k]
    if kw_en and not kw_zh:
        kw_zh, kw_en = kw_en, []
    paras, cur = [], []
    for i, l in enumerate(body):
        t = l["text"]
        if PII_RE.search(t):
            continue
        if cur and 15 <= l["x0"] - left <= 45 and l["x1"] >= rmax - 8:
            paras.append(C.join_lines(cur))
            cur = []
        cur.append(t)
    if cur:
        paras.append(C.join_lines(cur))
    abstract, abstract_en = _abstract(paras)

    return C.record(code=code, type=typ, session=session, title=title, title_en=title_en,
                    authors=authors, affiliations=affs, abstract=abstract, abstract_en=abstract_en,
                    keywords=kw_zh, keywords_en=kw_en, file=fname, page=page)


def _affils(lines):
    """「1.國立嘉義大學…；2.國立中興大學…；3.國立中興大學」（一行多個、跨行）→ 單位清單。"""
    lines = [C.strip_pii(t) for t in lines if t.strip() and not C.is_pii_line(t)]
    if not lines:
        return []
    s = C.join_lines(lines)
    s = N.fold_compat(s)
    parts = re.split(r"\s*[;；]\s*(?=\d{1,2}\s*[.．、])|(?<=[;；])\s*", s)
    parts = [p for p in parts if p and p.strip(" ;；")]
    numbered = []
    for p in parts:
        for q in re.split(r"(?<![\d.．,])(?=\d{1,2}\s*[.．]?\s*[A-Z" + CJK + r"])", p):
            if q.strip(" ;；"):
                numbered.append(q.strip(" ;；"))
    if any(re.match(r"^\d{1,2}\s*[.．]?\s*\S", q) for q in numbered):
        return C.split_affiliations(numbered)
    return [C.clean_text(re.sub(r"\s*[,，]?\s*\d{3,5}\s*[,，]?\s*$", "", q)) for q in numbered]


def _cbs_records(pages, fname):
    """中國生物學會年會：題目＋「主講人：…」；沒有題目的不收。"""
    out = []
    for pno, ls in enumerate(pages, 1):
        if not ls or ls[0]["text"] != "中國生物學會年會" or len(ls) < 4:
            continue
        theme = ls[1]["text"]
        rest = ls[2:]
        if rest[0]["text"].startswith("主講人"):
            continue
        r = _parse(rest, None, f"中國生物學會年會：{theme}", "oral", fname, pno)
        if r:
            out.append(r)
    return out


def extract(cfg) -> list[dict]:
    base = C.raw_main(cfg) / "2016"
    out = []
    for f in _files(base):
        pages = _pages(f)
        if "中國生物學會" in f.name:
            out += _cbs_records(pages, f.name)
            continue
        scode = _file_session_code(f.name)
        cur = None  # [code, session, type, page, lines]

        def flush():
            if cur and cur[4]:
                r = _parse(cur[4], cur[0], cur[1], cur[2], f.name, cur[3])
                if r:
                    out.append(r)

        for pno, ls in enumerate(pages, 1):
            if not ls:
                continue
            texts = [l["text"] for l in ls]
            t0 = _norm_code(texts[0])
            if CODE_RE.match(t0):
                flush()
                code = t0
                code = re.sub(r"^(P-oth-)(\d)$", r"\g<1>0\2", code)
                sess = re.sub(r"議程$", "", texts[1]) if len(texts) > 1 else None
                g = re.match(r"^(S-\d|PS-\d|FR-I{1,3})-", code)
                if g and sess:
                    sess = f"{sess} {g.group(1)}"  # 學生競賽組別、林務局場次
                typ = "poster" if code.startswith("P") else "oral"
                cur = [code, sess, typ, pno, ls[2:]]
            elif "主題演講" in texts[:2] and scode:
                flush()
                i = texts.index("主題演講")
                sess = texts[0] if i == 1 else None
                cur = [scode, sess, "keynote", pno, ls[i + 1:]]
            elif cur and texts[0] in ("口頭宣讀", "海報展示") and len(texts) <= 2:
                flush()
                cur = None
            elif cur:
                cur[4] = cur[4] + ls
        flush()
    # 主題演講的場次名稱（O-15 頁首沒有場次行）：沿用同檔其他篇的場次
    by_file = {}
    for r in out:
        if r["session"] and r["type"] != "keynote":
            by_file.setdefault(r["file"], r["session"])
    for r in out:
        if not r["session"]:
            r["session"] = by_file.get(r["file"])
    return out
