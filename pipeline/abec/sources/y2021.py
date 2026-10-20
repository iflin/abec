"""2021：27 份場次 PDF（O-A…O-M、O-Z、P-A…P-M、P-Z），每頁一篇（少數跨頁）。

每篇結構：
    編號：O-A01
    題目（中文，可能再接英文題目；或只有英文）
    作者 1*，作者 2 …
    1                     ← 上標編號單獨一行（pdftotext -layout）
    單位 …（可能接「通訊作者，地址。E-mail：…」）
    *
    通訊作者 …
    摘要 / Abstract
    內文 …
    關鍵字：… / Keywords: …

檔名決定 type（O = oral、P = poster）與場次（session = 檔名，如 "O-A"）。
"""

from __future__ import annotations

import re

from . import common as C
from .. import normalize as N

YEAR = 2021
ABSTRACT_LEVEL = "digital"
STAR = "corresponding"  # 作者名旁 * 是通訊作者（摘要中「通訊作者」），報告者另以議程／主總表為準

_CODE = re.compile(r"編號\s*[:：]\s*([OP])\s*-\s*([A-Z])\s*(\d+)")
_ABS_HEAD = re.compile(r"^(摘\s*要|Abstract|ABSTRACT)\s*[:：]?$")
_KW = re.compile(r"^\s*[【\[(（]?\s*(關鍵字詞|關鍵字|關鍵詞|key\s*-?\s*words?)\s*[】\])）]?\s*[:：]?", re.I)
_MARK = re.compile(r"^[\d\s,，*＊#†]+$")
# 作者行：名字後接上標數字（可接 *），以逗號／頓號／and 或行尾結束
_AUTH = re.compile(r"[A-Za-z" + C.CJK + r".\-]\s?\d{1,2}(?:\s*[,，]\s*\d{1,2})*\s*[*＊#]?\s*(?:[，,、;；]|\band\b|$)")
_CUT = re.compile(r"(?i)[。.,，;；:：]?\s*(通訊作者|聯絡作者|聯絡人|corresponding|e-?mail|電話|tel[:：.]|fax|傳真|地址|address).*$")
_MARK_PREFIX = re.compile(r"^(\d{1,2}(?:\s*,\s*\d{1,2})*\s*[*＊#]?|[*＊#])\s*(?=[A-Za-z" + C.CJK + r"])")
_INST = re.compile(r"大學|學院|研究所|學系|研究院|研究中心|博物館|試驗所|保育中心|管理處|動物園|協會|公司|"
                   r"(?i:department|university|institute|college|school|museum|academia|center|centre|council|zoo|laboratory)")


def _join(lines) -> str:
    """接回硬換行。行尾連字號（Word 排版不自動斷字，視為真的連字號）保留並直接相連。"""
    out = []
    for ln in lines:
        s = ln.strip()
        if out and s and re.search(r"[^\W\d_]-$", out[-1]) and not N.has_cjk(out[-1][-2:]):
            out[-1] = out[-1] + s
        else:
            out.append(s)
    return C.join_lines(out)


def _indent(s: str) -> int:
    return len(s) - len(s.lstrip(" "))


def _is_author_line(s: str) -> bool:
    s = s.strip()
    if not s:
        return False
    hits = _AUTH.findall(s)
    if not hits:
        return False
    # 題目裡偶有數字（如 "Oxidase1 Gene"）：作者行必須以上標或分隔結尾，或有兩個以上作者
    return bool(re.search(r"\d\s*[*＊#]?$|[*＊#]$", s)) or len(hits) >= 2


def _split_title(lines: list[str]):
    lines = [l.strip() for l in lines if l.strip()]
    zh, en = [], []
    if lines and not N.has_cjk(lines[0]) and any(N.has_cjk(l) for l in lines):
        # 英文題目在前、中文在後
        k = next(i for i, l in enumerate(lines) if N.has_cjk(l))
        en, zh = lines[:k], lines[k:]
    else:
        for s in lines:
            if zh and not en and not N.has_cjk(s) and re.match(r"[A-Z]", s) and N.has_cjk(" ".join(zh)) \
                    and not re.search(r"[(（][^)）]*$", zh[-1]):
                en.append(s)
            elif en:
                en.append(s)
            else:
                zh.append(s)
    title = _join(zh).replace("\n", " ") if zh else None
    title_en = _join(en).replace("\n", " ") if en else None
    if not title:
        title, title_en = title_en, None
    return (C.clean_title(title) if title else None), (C.clean_text(title_en, tai=False) if title_en else None)


def _clean_affil(text: list[str]) -> str:
    kept = []
    for t in text:
        m = _CUT.search(t)
        if m:
            t = t[:m.start()]
            if t.strip():
                kept.append(t)
            break
        if C.is_pii_line(t):
            break
        kept.append(t)
    v = _join(kept).replace("\n", " ")
    v = C.strip_pii(v)
    # 中文：「單位。地址」→ 去掉地址段
    segs = [x for x in re.split(r"[。]", v)]
    out_segs = []
    for seg in segs:
        keep = []
        for part in re.split(r"[，]", seg):
            if _is_addr(part):
                break
            keep.append(part)
        seg = "，".join(k for k in keep if k.strip())
        if seg.strip():
            out_segs.append(seg)
    v = "。".join(out_segs)
    if not N.has_cjk(v):
        # 英文：逗號分段，去掉門牌、路名、郵遞區號
        parts = [x.strip() for x in v.split(",")]
        parts = [re.sub(r"\s*\d{3}-\d{4}\b|(?<=[A-Za-z])\d{3,6}\b", "", x).strip() for x in parts
                 if not _EN_ADDR.search(x)]
        v = ", ".join(x for x in parts if x)
    # 去掉郵遞區號（"Keelung 20224, Taiwan" → "Keelung, Taiwan"）
    v = re.sub(r"\s+\d{3,6}(?=\s*[,，]|\s*$)", "", v)
    v = re.sub(r"(?<=[,，])\s*\d{3,6}\s+(?=[A-Z])", " ", v)
    return v.strip(" ,，。.;；:：")


_EN_ADDR = re.compile(r"(?i)\b(no\.|road|rd\.?|st\.|street|sec\.|section|lane|ln\.|alley|dist\.)(?=\s|$)|^\d[\d\-\s]*$")


def _is_addr(seg: str) -> bool:
    seg = seg.strip()
    if re.search(r"[\d一二三四五六七八九十]+\s*號|[路街]\s*\S{0,3}段|[路街巷]\s*\d|^\S{0,4}室$", seg):
        return True
    return bool(re.match(r"^(臺|台)?\S{1,3}[市縣]", seg) and re.search(r"[路街巷]", seg) and not _INST.search(seg))


def _affiliations(lines: list[str]) -> list[str]:
    """上標行 + 單位文字 → 依編號排列。純「*」群組（通訊作者）整組丟掉。
    原始檔偶有上標編號重複（1、1、1）：重複者視為下一號。"""
    groups: list[list] = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if _MARK.match(s):
            groups.append([[int(x) for x in re.findall(r"\d+", s)], [], "*" in s and not re.search(r"\d", s)])
            continue
        m = _MARK_PREFIX.match(s)
        if m and (not groups or groups[-1][1] or True):
            mk = m.group(1)
            groups.append([[int(x) for x in re.findall(r"\d+", mk)], [s[m.end():]],
                           not re.search(r"\d", mk)])
            continue
        if not groups:
            groups.append([[], [], False])
        g = groups[-1]
        # 上標字被排到單位文字之後（"…學府路 1" / "1*" / "號。E-mail"）：沒有編號的文字群組吸收下一個編號
        g[1].append(s)
    # 修正：文字在前、編號在後的情形（版面把上標排到第一行文字之後）
    fixed = []
    for g in groups:
        if fixed and not fixed[-1][0] and not fixed[-1][2] and fixed[-1][1] and (g[0] or g[2]):
            fixed[-1][0] = g[0]
            fixed[-1][2] = g[2]
            fixed[-1][1].extend(g[1])
            continue
        fixed.append(g)
    items: dict[int, str] = {}
    for nums, text, star_only in fixed:
        if not text:
            continue
        if star_only:
            # 「*」群組通常只有通訊作者資訊；偶爾前面是漏標編號的單位
            v = _clean_affil(text)
            if v and _INST.search(v) and v not in items.values():
                items[(max(items) + 1) if items else 1] = v
            continue
        # 版面把下一個上標排進同一行："…Taiwan 7 Institute of …"
        parts = [(nums, text)]
        joined = " ".join(text)
        nxt = (max(nums) if nums else 0) + 1
        mm = re.search(r"\s(" + str(nxt) + r")\s+(?=[A-Z" + C.CJK + "])", joined)
        if nums and mm and _INST.search(joined[mm.end():]) and _INST.search(joined[:mm.start()]):
            parts = [(nums, [joined[:mm.start()]]), ([nxt], [joined[mm.end():]])]
        for ns, tx in parts:
            v = _clean_affil(tx)
            if not v:
                continue
            k = ns[0] if ns else (max(items) + 1 if items else 1)
            if k in items:
                k = max(items) + 1
            items[k] = v
    return [C.clean_text(items[k]) for k in sorted(items)]


_PAREN_NAME = re.compile(r"^([" + C.CJK + r"]{2,5})\s*[(（]([A-Za-z .,\-']+)[)）]$|^([A-Za-z .,\-']+?)\s*[(（]([" + C.CJK + r"]{2,5})[)）]$")


def _authors(txt: str):
    s = N.fold_compat(txt)
    # 括號內的逗號（"陳又瑄(Chen, You-Hsuan)"）不是分隔
    s = re.sub(r"[(（][^)）]*[)）]", lambda m: m.group(0).replace(",", " ").replace("，", " "), s)
    # 名字遺漏的孤立上標（"王一匡 2*， 3，莊伶萱 3"）
    s = re.sub(r"[，、]\s*\d{1,2}\*?\s*(?=[，、])", "", s)
    authors = C.split_authors(s)
    # "Wen-Ta, Li 1*"：英文名被逗號切開
    if any(a["affil"] for a in authors):
        out = []
        for a in authors:
            if out and not N.has_cjk(a["name"]) and " " not in a["name"] and not out[-1]["affil"] \
                    and not out[-1]["presenter"] and not N.has_cjk(out[-1]["name"]):
                prev = out.pop()
                a = {**a, "name": f"{prev['name']} {a['name']}"}
            out.append(a)
        authors = out
    zh, en = [], []
    for a in authors:
        m = _PAREN_NAME.match(a["name"].strip())
        if m:
            cn = m.group(1) or m.group(4)
            ln = (m.group(2) or m.group(3)).strip()
            ln = re.sub(r"\s+", " ", ln)
            zh.append({**a, "name": cn})
            en.append({**a, "name": ln})
        else:
            zh.append(a)
    if en and len(en) != len(zh):
        en = []
    return zh, en


def _is_affil_start(s: str) -> bool:
    s = s.strip()
    return bool(_MARK.match(s) or _MARK_PREFIX.match(s) or C.is_pii_line(s)
                or (_INST.search(s) and not _AUTH.search(s)))


_FWP = "，。、；：！？（）「」『』"


def _tight(t: str) -> str:
    """排版撐開的全形標點兩側空白（「等 。」「、 ebony」）。"""
    t = re.sub(f"(?<=[{C.CJK}{_FWP}])[ \t]+(?=[{_FWP}])", "", t)
    t = re.sub(f"(?<=[{_FWP}])[ \t]+(?=[{C.CJK}{_FWP}A-Za-z])", "", t)
    return t


def _body(lines: list[str]):
    """摘要內文 → (abstract, keywords, keywords_en)。以縮排判斷段落。"""
    body, kw_lines, kws = [], [], []
    in_kw = None
    for ln in lines:
        if not ln.strip():
            continue
        m = _KW.match(ln)
        if m:
            in_kw = [ln.strip()]
            kws.append(in_kw)
            continue
        if in_kw is not None:
            in_kw.append(ln.strip())
            continue
        body.append(ln)
    if body:
        base = min(_indent(b) for b in body)
        out = []
        for i, b in enumerate(body):
            if i and _indent(b) >= base + 2:
                out.append("")
            out.append(b)
        if C.is_pii_line(out[-1]):
            out = out[:-1]
        abstract = C.clean_abstract(_tight(_join(out)))
    else:
        abstract = None
    kz, ke = [], []
    for k in kws:
        txt = _join(k).replace("\n", " ")
        vals = C.split_keywords(txt)
        if re.match(r"\s*[【\[(（]?\s*key", txt, re.I):
            ke += vals
        else:
            kz += vals
    return abstract, kz, ke


def _parse(code: str, lines: list[str], fname: str, page: int, kind: str, session: str) -> dict:
    lines = lines[1:]  # 去掉編號行
    ai = next((i for i, l in enumerate(lines) if _ABS_HEAD.match(l.strip())), None)
    head = [l for l in (lines if ai is None else lines[:ai]) if l.strip()]
    rest = [] if ai is None else lines[ai + 1:]
    # 作者行：第一個有上標的行（不是第一行）
    cands = [i for i, l in enumerate(head) if i > 0 and _is_author_line(l) and not _MARK.match(l.strip())]
    strong = [i for i in cands if len(_AUTH.findall(head[i])) >= 2 or re.search(r"[*＊#]\s*$", head[i])]
    au = strong[0] if strong else (cands[0] if cands else None)
    if au is None:
        # 沒有上標：單位行之前一行是作者
        fi = next((i for i, l in enumerate(head) if i > 1 and _is_affil_start(l)), len(head))
        au = max(fi - 1, 1)
    fi = next((i for i in range(au + 1, len(head)) if _is_affil_start(head[i])
               and not (i + 1 < len(head) and _MARK.match(head[i].strip()) and re.match(r"\s*[，、,]", head[i + 1]))),
              len(head))
    title, title_en = _split_title(head[:au])
    auth_txt = _join(head[au:fi]).replace("\n", " ")
    authors, authors_en = _authors(auth_txt) if auth_txt else ([], [])
    affiliations = _affiliations(head[fi:])
    abstract, kz, ke = _body(rest)
    # 只有英文摘要：關鍵字就是唯一語言的關鍵字
    if abstract and not N.has_cjk(abstract) and ke and not kz:
        kz, ke = ke, []
    return C.record(code=code, type=kind, session=session, title=title, title_en=title_en,
                    authors=authors, authors_en=authors_en, affiliations=affiliations, abstract=abstract,
                    keywords=kz, keywords_en=ke, file=fname, page=page)


def extract(cfg) -> list[dict]:
    base = C.raw_main(cfg) / "2021"
    out = []
    for pdf in sorted(base.glob("[OP]-*.pdf")):
        kind = "oral" if pdf.name.startswith("O") else "poster"
        session = pdf.stem
        pages = C.pdf_pages(pdf, layout=True)
        cur, cur_code, cur_page = None, None, None
        for pno, ptxt in enumerate(pages, 1):
            plines = ptxt.split("\n")
            # 去掉頁首尾空白行，讓跨頁段落直接相連
            while plines and not plines[-1].strip():
                plines.pop()
            while plines and not plines[0].strip():
                plines.pop(0)
            for ln in plines:
                m = _CODE.search(ln)
                if m and ln.strip().startswith("編號"):
                    if cur is not None:
                        out.append(_parse(cur_code, cur, pdf.name, cur_page, kind, session))
                    cur_code = f"{m.group(1)}-{m.group(2)}{m.group(3)}"
                    cur, cur_page = [ln], pno
                elif cur is not None:
                    cur.append(ln)
        if cur is not None:
            out.append(_parse(cur_code, cur, pdf.name, cur_page, kind, session))
    return out
