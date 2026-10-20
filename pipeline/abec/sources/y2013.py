"""2013：2013-議題-含議題分類.pdf（林務局結案報告，附件一為研討會議程）。只有題目、無摘要。

取用範圍：
  - 附件一「開幕演講／專題演講（一）～（三）」：講題、講者、單位；
  - 「林務局 2012 年研究計畫成果發表會議程」表格（18 場，主總表沒有收；編號只是表內序號，
    不當議程編號）；
  - 「論文宣讀議程」：O01-01 …，主題取自場次標題「論文宣讀 A-1（…）主題：行為生態學」；
  - 「參展壁報」：P01-01 …，主題取自「主題 2：植物生態學」標題。
不取：計畫說明、工作坊／論壇、參展單位、得獎名單、工作人員名冊（含聯絡電話、email）。

每篇：題目（中文；同時印英文題目時另放 title_en）＋作者行（頓號／逗號分隔，可能折行）。
"""

from __future__ import annotations

import re

from . import common as C
from .. import normalize as N

YEAR = 2013
ABSTRACT_LEVEL = "none"

FILE = "2013-議題-含議題分類.pdf"
CJK = C.CJK

INCLUDE_FORESTRY = True  # 林務局成果發表 18 場（主總表未收；2026-10-20 使用者確認收錄，與 2011、2012 一致）

CODE_LINE = re.compile(r"^\s*(?:\d{1,2}:\d{2}\s+)?([OP]\d{2}-\d{2})\s+(.*\S)\s*$")
ORAL_HEAD = re.compile(r"論文宣讀\s*[A-Z]-\d.*主題[:：]\s*(\S+)")
POSTER_HEAD = re.compile(r"^\s*主題\s*(\d+)\s*[:：]\s*(\S+)")
STOP = re.compile(r"^\s*(報告時間|論文宣讀|參展壁報|參展單位|附件|\d{4}\s*年\s*\d+\s*月\s*\d+\s*日（星期)")

_CJK_NAME = f"[{CJK}]{{2,5}}\\s?[\\d,*#]*"
_EN_WORD = r"[A-Z][\w‐\-'’.]*"
_EN_NAME = rf"(?:and\s+)?{_EN_WORD}(?:\s+(?:{_EN_WORD}|de|van|von|der|da|la|del|le)){{1,4}}\s?[\d,*#]*"
_BI_NAME = f"[{CJK}]{{2,5}}\\s*[(（][A-Za-z][^()（）]*[)）]\\s*[\\d,*#]*"
# 折行造成的名字碎片（只在作者續行允許）
_FRAG = f"[{CJK}]{{1,3}}|[{CJK}]{{2,5}}\\s*[(（][A-Za-z][^()（）]*|[{CJK}]{{1,3}}\\s*[(（][A-Za-z][^()（）]*[)）]\\s*[\\d,*#]*|[(（]?[^()（）]*[)）]\\s*[\\d,*#]*|[A-Za-z‐\\-]+"
_NOT_NAME = re.compile(r"\b(of|in|the|on|for|to|from|by|with|at|Taiwan|Taiwanese|National|Park|Islands?|Species|"
                       r"Forest|River|Mountains?|Ants?|Birds?|Study|Effects?|Ecology|Southern|Northern|Eastern|"
                       r"Western|Central|Lowland|Rainforest|University|Methods?|Diversity|Environments?|"
                       r"Decisions?|Sea|Lake|Reservoir|Network)\b")


def _name_tokens(line: str):
    s = line.strip().strip("、,，")
    toks = [re.sub(r"^and\s+", "", t) for t in re.split(r"\s*[、，,]\s*|\s+and\s+", s) if t]
    return [t for t in toks if t]


def _is_name_line(line: str, cont: bool = False) -> bool:
    """整行都是人名（頓號／逗號分隔）。cont=True 表示前一行已是作者行，允許頭尾是折斷的名字；
    第一行作者行的最後一個名字也可能折到下一行。"""
    toks = _name_tokens(line)
    if not toks:
        return False
    for i, t in enumerate(toks):
        t = t.strip()
        edge = (i == 0 and cont) or (i == len(toks) - 1 and (cont or len(toks) > 1))
        if re.fullmatch(_CJK_NAME, t) or re.fullmatch(_BI_NAME, t):
            continue
        if re.fullmatch(_EN_NAME, t) and not _NOT_NAME.search(t):
            continue
        if edge and re.fullmatch(_FRAG, t) and not _NOT_NAME.search(t):
            continue
        # 姓在前、以逗號分隔的英文名（「Huang, Chung-Hsing, Lin, Chung-Ping」）
        if len(toks) > 1 and not N.has_cjk(line) and re.fullmatch(_EN_WORD + r"\s?[\d,*#]*", t) \
                and not _NOT_NAME.search(t):
            continue
        return False
    return True


def _merge_surname_first(toks):
    """「Chou」「Lien-Siang」→「Chou Lien-Siang」。"""
    out = []
    i = 0
    while i < len(toks):
        t = toks[i].strip()
        if i + 1 < len(toks) and re.fullmatch(r"[A-Z][a-z]+", t) and re.fullmatch(r"[A-Z][a-z]+-[A-Za-z]+", toks[i + 1].strip()):
            out.append(t + " " + toks[i + 1].strip())
            i += 2
        else:
            out.append(t)
            i += 1
    return out


def _split_title(lines: list[str]):
    """題目行 → (中文題目, 英文題目)。中文題目後面整行英文的，是英文題目。"""
    zh, en = [], []
    for ln in lines:
        if en:
            en.append(ln)
        elif zh and N.has_cjk(" ".join(zh)) and not N.has_cjk(ln) and re.match(r"^[A-Z]", ln.strip()) \
                and len(ln.split()) >= 2:
            en.append(ln)
        else:
            zh.append(ln)
    t = C.join_lines(zh)
    if en:
        # 中文行尾已經開始的英文題目（「…平台 Taiwan」＋「Encyclopedia of Life…」）
        m = re.search(f"(?<=[{CJK}）)])\\s+([A-Z][^{CJK}]*)$", t)
        if m and (len(m.group(1).split()) >= 3 or not re.search(r"[(（]", m.group(1))):
            t, en = t[:m.start()], [m.group(1)] + en
    else:
        # 同一行內「中文題目 English Title」
        m = re.search(f"(?<=[{CJK}）)])\\s+([A-Z][A-Za-z'’\\-]*(?:\\s+[^{CJK}]+){{2,}})$", t)
        if m and N.has_cjk(t[:m.start()]):
            t, en = t[:m.start()], [m.group(1)]
    te = C.join_lines(en) if en else None
    return t, te


def _bilingual_authors(s: str):
    """「黃郅凱(Chih-Kai Huang)、李亞夫(Ya-Fu Lee)」→ (中文作者, 英文作者)。"""
    toks = _name_tokens(s)
    zh, en = [], []
    for t in toks:
        m = re.match(f"^([{CJK}]{{2,5}})\\s*[(（]([^()（）]+)[)）]?\\s*([\\d,*#]*)$", t.strip())
        if m:
            zh.append(m.group(1) + m.group(3))
            en.append(m.group(2).replace("‐", "-").strip() + m.group(3))
        else:
            zh.append(t)
            en.append(t)
    return C.split_authors("、".join(zh)), C.split_authors(", ".join(en))


def _entry(lines, code, session, page):
    """lines：編號之後（含編號行的題目部分）到下一個編號前的文字行。"""
    lines = [ln.strip() for ln in lines if ln.strip()]
    # 作者區：最前面一個「本身是人名行、之後各行也都是人名（或折斷的名字）」的行
    j = next((k for k in range(1, len(lines)) if _is_name_line(lines[k])
              and all(_is_name_line(x, cont=True) for x in lines[k + 1:])), len(lines))
    # 單獨一個短中文詞接在題目後面（「性差別」），後面又有作者行時，視為題目續行
    while j < len(lines) - 1 and len(_name_tokens(lines[j])) == 1 and N.has_cjk(lines[j]) \
            and not re.search(r"[(（]", lines[j]):
        j += 1
    title, title_en = _split_title(lines[:j])
    auth = C.join_lines(lines[j:])
    if re.search(r"[(（][A-Z]", auth):
        authors, authors_en = _bilingual_authors(auth)
    elif not N.has_cjk(auth):
        authors, authors_en = C.split_authors(", ".join(_merge_surname_first(_name_tokens(auth.replace("‐", "-"))))), []
    else:
        authors, authors_en = C.split_authors(auth.replace("‐", "-")), []
    return C.record(code=code, type="oral" if code and code[0] == "O" else ("poster" if code else "oral"),
                    session=session, title=C.clean_title(title),
                    title_en=C.clean_title(title_en) if title_en else None,
                    authors=authors, authors_en=authors_en, file=FILE, page=page)


def _keynotes(pages):
    """附件一第一頁：開幕演講與專題演講。"""
    out = []
    for pi, txt in enumerate(pages):
        if not txt.lstrip().startswith("附件一") or "開幕演講" not in txt:
            continue
        blocks = re.split(r"\n\s*(?=開幕演講|專題演講)", txt)
        for b in blocks:
            m = re.match(r"(開幕演講|專題演講（[一二三四]）)", b.strip())
            if not m:
                continue
            label = m.group(1)
            bt = b.split("演講者")[0]
            tl = re.split(r"講\s*題\s*[:：]", bt, maxsplit=1)
            if len(tl) < 2:
                continue
            tlines = [ln.strip() for ln in tl[1].splitlines() if ln.strip()]
            zh = [ln for ln in tlines if ln.startswith("（")]
            main = [ln for ln in tlines if not ln.startswith("（")]
            title = C.join_lines(main)
            title_en = None
            if zh:  # 英文講題＋（中文講題）
                title_en, title = title, C.join_lines(zh).strip("（）")
            sp = b.split("演講者", 1)[1].lstrip("：: ")
            slines = [ln.strip() for ln in sp.splitlines() if ln.strip() and not re.fullmatch(r"\d+", ln.strip())]
            first = re.split(r"\s{2,}", slines[0], maxsplit=1)
            name = re.sub(r"^Dr\.\s*|博士$", "", first[0]).strip()
            affs = ([first[1]] if len(first) > 1 else []) + slines[1:]
            out.append(C.record(type="keynote", session=label, title=C.clean_title(title),
                                title_en=C.clean_title(title_en) if title_en else None,
                                authors=C.split_authors(name),
                                affiliations=C.split_affiliations([a for a in affs if not C.is_pii_line(a)]),
                                file=FILE, page=pi + 1))
        break
    return out


def _forestry(path, pages):
    """林務局成果發表議程表：用 pdfplumber 取表格（序號、類別、名稱、報告者、單位、日期、時間）。"""
    import pdfplumber

    out = []
    idx = [i for i, t in enumerate(pages) if "林務局 2012 年研究計畫成果發表會議程" in t]
    if not idx:
        return out
    with pdfplumber.open(str(path)) as pdf:
        for i in range(idx[0], min(idx[0] + 3, len(pdf.pages))):
            for tab in pdf.pages[i].extract_tables():
                for row in tab:
                    cells = [N.fold_compat(c or "").strip() for c in row]
                    if len(cells) < 5 or not re.fullmatch(r"\d{1,2}", cells[0]):
                        continue
                    title = C.join_lines(cells[2].splitlines())
                    title_en = None
                    m = re.search(f"(?<=[{CJK}）)])\\s*([A-Z][A-Za-z]+(?:\\s+[^{CJK}]+){{2,}})$", title)
                    if m:
                        title, title_en = title[:m.start()], m.group(1)
                    out.append(C.record(
                        type="oral", session="林務局2012年研究計畫成果發表", title=C.clean_title(title),
                        title_en=C.clean_title(title_en) if title_en else None,
                        authors=C.split_authors(cells[3]) if cells[3] else [],
                        affiliations=C.split_affiliations([C.join_lines(cells[4].splitlines())]) if cells[4] else [],
                        file=FILE, page=i + 1))
            if "工作坊" in pages[i + 1 if i + 1 < len(pages) else i]:
                break
    return out


def extract(cfg) -> list[dict]:
    path = C.raw_main(cfg) / "2013" / FILE
    # Word 轉出的 PDF 含康熙部首等相容字（「⾏」），先摺回一般漢字再比對
    pages = [N.fold_compat(p) for p in C.pdf_pages(path, layout=True)]
    out = _keynotes(pages)
    if INCLUDE_FORESTRY:
        out += _forestry(path, pages)

    sessions_by_num = {}
    entries = []  # [code, session, page, lines]
    cur = None
    session = None
    in_prog = False
    for pi, txt in enumerate(pages):
        for ln in txt.splitlines():
            if ln.strip() in ("論文宣讀議程", "參展壁報"):
                in_prog = True
                cur = None
                continue
            if not in_prog:
                continue
            if in_prog and re.search(r"參展單位|附件二|得獎名單", ln):
                in_prog = False
                cur = None
                break
            mh = ORAL_HEAD.search(ln)
            mp = POSTER_HEAD.match(ln)
            if mh:
                session, cur = mh.group(1), None
                continue
            if mp:
                session, cur = mp.group(2), None
                sessions_by_num[("P", int(mp.group(1)))] = session
                continue
            if STOP.match(ln) or re.fullmatch(r"\s*\d{1,3}\s*", ln) or not ln.strip():
                if STOP.match(ln):
                    cur = None
                continue
            mc = CODE_LINE.match(ln)
            if mc:
                code = mc.group(1)
                cur = [code, session, pi + 1, [mc.group(2)]]
                entries.append(cur)
                if code[0] == "O" and session:
                    sessions_by_num.setdefault(("O", int(code[1:3])), session)
                continue
            if cur is not None:
                cur[3].append(ln)
        if not in_prog and entries:
            break
    seen = set()
    for code, sess, page, lines in entries:
        if code in seen:
            continue
        seen.add(code)
        num = int(code[1:3])
        if code[0] == "P":
            sess = sessions_by_num.get(("P", num)) or sessions_by_num.get(("O", num)) or sess
        out.append(_entry(lines, code, sess, page))
    return out
