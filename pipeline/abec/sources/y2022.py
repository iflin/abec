"""2022（第 33 屆，臺東大學，約九成線上）：大會手冊 PDF。

來源（網路資料/2022/，皆為臺東大學生命科學系網站下載）：
  * `187355415.pdf`（69 頁，Word 轉出，有文字層）——大會手冊，本模組唯一的解析來源：
      p3–14   大會議程（各場地、時段、主持人；口頭只寫編號範圍）
      p15–29  專題演講講者簡介（不轉）
      p31–39  口頭論文發表名冊（表格：組別編號／題目／姓名／發表教室）
      p41–44  壁報論文發表名冊【競賽組】（P-X-n）
      p45–50  壁報論文發表名冊【一般組】（N-X-n）
      p51–68  專題演講摘要（每頁一篇，有作者、單位、摘要、關鍵字）
      p69     「發表摘要專區」：一般論文摘要只以 QR code 連到外部，手冊內沒有
  * `231529644.pdf`（12 頁）＝上列 p3–14 的大會議程，內容逐字相同，不另外解析。
  * `155275254.pdf`（2 頁）＝壁報競賽組優選得獎名單，另整理成 data/extra/awards_2022.tsv，不在此轉出。

名冊只列「發表者」一人（得獎名單的欄名就是「發表者」），沒有共同作者與單位，
因此一般論文的 authors 只有報告者一人（flag authors_from_presenter_only），沒有摘要。
專題演講摘要頁有完整作者（* 為通訊作者，存成 corresponding），報告者以議程的講者為準。

名冊表格用 pdfplumber 取（儲存格內的換行即題目的硬換行）；中文題目後接英文題目的
（O-G-1、P-J-9、P-J-11、P-M-1）拆成 title／title_en。
session = 類別名稱（「動物行為與演化」…，口頭、壁報共用 A–M 字母）；壁報 P- 為競賽組、N- 為一般組。

林務局專場（1/18 第二場地，7 篇保育成果報告）議程標為「專題演講」，但摘要頁沒有【專題演講】頁首，
與受邀學者的演講不同，這裡記為 oral、session「林務局專場」。
議程中有、但手冊沒有摘要的演講（胡哲明、顏聖紘、江友中、劉烱錫）只轉題目與講者。
「推動生態技師座談會」（周蓮香）是座談，不轉。
"""

from __future__ import annotations

import re

from . import common as C
from .. import normalize as N

YEAR = 2022
ABSTRACT_LEVEL = "digital"
STAR = "presenter"  # 名冊的姓名即發表者；專題摘要頁的 * 是通訊作者，另以 corresponding 標記

BOOK = "187355415.pdf"
LIST_PAGES = range(31, 51)
ABS_PAGES = range(51, 69)

_CAT = re.compile(r"類別\s*[:：]\s*([A-Z])\s*[、.]\s*(\S+)")
_CODE = re.compile(r"^([OPN])-([A-Z])-(\d+)$")

# 專題演講（議程 p3–6）。page = 摘要頁；None = 手冊沒有摘要，題目取自議程（agenda_page）。
# speaker 用來在摘要頁作者中標出報告者。
KEYNOTES = [
    dict(page=51, speaker="林思民", session="特邀主講"),
    dict(page=52, speaker="Aileen P. Maypa", session="國際邀請演講"),
    dict(page=53, speaker="Kenta Watanabe", session="國際邀請演講"),
    dict(page=54, speaker="楊懿如", session="邀請演講"),
    dict(page=55, speaker="林幸助", session="邀請演講"),
    dict(page=56, speaker="Te-Yu Liao", session="邀請演講"),
    dict(page=None, agenda_page=4, speaker="胡哲明", session="邀請演講",
         title="從標本資料庫看臺灣植物自然史", affil="國立臺灣大學生態學與演化生物學研究所"),
    dict(page=57, speaker="王一匡", session="邀請演講"),
    dict(page=58, speaker="蔡政修", session="邀請演講"),
    dict(page=59, speaker="Yinphan Tsang", session="國際邀請演講"),
    dict(page=60, speaker="林惠真", session="邀請演講"),
    dict(page=None, agenda_page=4, speaker="顏聖紘", session="邀請演講",
         title="外來入侵種議題上的政策、科學與教育缺口", affil="國立中山大學生物科學系"),
    dict(page=61, speaker="Pei-Luen Lu", session="邀請演講"),
    dict(page=None, agenda_page=4, speaker="江友中", session="閉幕演講",
         title="瀕危物種的何去何從", affil="國立中山大學生物科學系"),
    dict(page=None, agenda_page=6, speaker="劉烱錫", session="邀請演講",
         title="守護台東環境 發揚原住民生態文化", affil=None),
    # 1/18 第二場地，林務局保育組主持
    dict(page=62, speaker="廖朝盛", session="林務局專場", kind="oral"),
    dict(page=63, speaker="林清隆", session="林務局專場", kind="oral"),
    dict(page=64, speaker="林文隆", session="林務局專場", kind="oral"),
    dict(page=65, speaker="曾翌碩", session="林務局專場", kind="oral"),
    dict(page=66, speaker="莊孟憲", session="林務局專場", kind="oral"),
    dict(page=67, speaker="蔡若詩", session="林務局專場", kind="oral"),
    dict(page=68, speaker="林育秀", session="林務局專場", kind="oral"),
]


# ---------- 發表名冊 ----------

def _split_title(cell: str):
    """儲存格文字 → (中文題目, 英文題目)。中文行之後、整段沒有中文的英文行才算英文題目。"""
    lines = [l.strip() for l in cell.split("\n") if l.strip()]
    k = None
    if N.has_cjk(lines[0]):
        for i in range(1, len(lines)):
            rest = lines[i:]
            prev = " ".join(lines[:i])
            if not any(N.has_cjk(l) for l in rest) and re.match(r"[A-Z]", lines[i]) \
                    and prev.count("(") + prev.count("（") <= prev.count(")") + prev.count("）"):
                k = i
                break
    zh, en = (lines[:k], lines[k:]) if k else (lines, [])
    title = C.join_lines(zh).replace("\n", " ")
    title_en = C.join_lines(en).replace("\n", " ") if en else None
    return C.clean_title(title), (C.clean_text(title_en, tai=False) if title_en else None)


_PAREN = re.compile(r"^(.+?)\s*[(（]\s*(.+?)\s*[)）]$")


def _presenters(cell: str):
    """姓名欄 → (authors, authors_en)。處理「孫誼 (Yi Sun)」「Jui-Hung Tai (戴睿紘)」「莫艾奇 Aziz J Mulla」
    「Wei Khang Harris Heng 王偉康」「Li-Chi, Cheng」「翁仕賢,蔡孟汎」（兩位）。"""
    s = N.clean_space(N.fold_compat(cell).replace("\n", " "), join_cjk=False)
    s = re.sub(r"\s+", " ", s).strip()
    if N.has_cjk(s) and not re.search("[A-Za-z]", s):
        names = [x.replace(" ", "") for x in re.split(r"\s*[,，、]\s*", s) if x.strip()]
        return [{"name": n, "affil": [], "presenter": True} for n in names], []
    if not N.has_cjk(s):
        s = re.sub(r"^([A-Z][\w\-]+),\s*([A-Z][\w\-]+)$", r"\1 \2", s)  # "Li-Chi, Cheng"
        return [{"name": s, "affil": [], "presenter": True}], []
    m = _PAREN.match(s)
    if m:
        a, b = m.group(1), m.group(2)
    else:
        m = re.match(rf"^([{C.CJK}]+)\s+([A-Za-z].*)$", s) or re.match(rf"^([A-Za-z].*?)\s+([{C.CJK}]+)$", s)
        a, b = m.group(1), m.group(2)
    zh, en = (a, b) if N.has_cjk(a) else (b, a)
    return [{"name": zh.replace(" ", ""), "affil": [], "presenter": True}], \
           [{"name": en, "affil": [], "presenter": True}]


def _listing(pdf, pages_text) -> list[dict]:
    cats: dict[str, str] = {}
    out = []
    for pno in LIST_PAGES:
        txt = pages_text[pno - 1]
        for m in _CAT.finditer(txt):
            cats[m.group(1)] = m.group(2)
        for table in pdf.pages[pno - 1].extract_tables():
            for row in table:
                code = (row[0] or "").strip().replace(" ", "")
                m = _CODE.match(code)
                if not m:
                    continue
                kind = "oral" if m.group(1) == "O" else "poster"
                title, title_en = _split_title(row[1])
                name = row[2] if len(row) > 2 and row[2] else None
                if not name:
                    # 表格框線缺漏（P-K-1）：從版面文字該行行尾取姓名
                    ln = next(l for l in txt.split("\n") if re.match(rf"\s*{re.escape(code)}\s", l))
                    name = re.split(r"\s{2,}", ln.strip())[-1]
                authors, authors_en = _presenters(name)
                out.append(C.record(code=code, type=kind, session=cats[m.group(2)], title=title, title_en=title_en,
                                    authors=authors, authors_en=authors_en, file=BOOK, page=pno,
                                    flags=["authors_from_presenter_only"]))
    return out


# ---------- 專題演講摘要 ----------

_HEADER = re.compile(r"^\s*【[^】]+】")
_ABS_HEAD = re.compile(r"^\s*(摘\s*要|Abstract)\s*$")
_KW = re.compile(r"(關鍵[字詞]|Key\s*words?)\s*[:：]", re.I)
_MARKS = re.compile(r"^[\d\s,*＊]+$")
_AFF_START = re.compile(r"^\s*(\d{1,2}\*?|\*)\s*[.．]?\s*(?=[A-Z" + C.CJK + r"])")


def _author_line(s: str) -> bool:
    s = s.strip()
    if s.startswith("Authors:"):
        return True
    # 名字後接上標數字：「楊懿如 14*、李承恩 24」「Pei-Luen Lu1*、Cheng-Xuan Cai 1」
    return len(re.findall(rf"[A-Za-z{C.CJK}]\s?\d{{1,2}}\*?(?:\s*[,，、]|\s*$|\s*and\b|\s+[A-Z{C.CJK}])", s)) >= 1 \
        and not re.search(r"大學|學系|學會|協會|中心|University|Department", s)


def _split_digits(nums: str, n_aff: int) -> list[int]:
    """上標黏在一起（「14*」= 1、4；「12*」= 1、2）：數字大於單位數時逐位拆開。"""
    out = []
    for x in re.findall(r"\d+", nums):
        v = int(x)
        out += [int(d) for d in x] if v > n_aff and len(x) > 1 else [v]
    return out


def _parse_authors(txt: str, n_aff: int, speaker: str):
    s = N.fold_compat(txt).replace("Authors:", "").replace("¹", "1")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+and\s+", ", ", s)
    # 「林文隆 1*楊正雄 2」「Annadel S. Cabanban3 Alan T. White4」：上標後直接接下一位
    s = re.sub(rf"(\d\*?)\s*(?=[{C.CJK}A-Z])", r"\1、", s)
    parts = [p.strip() for p in re.split(r"\s*[、，,]\s*(?=[^\d\s*])", s) if p.strip()]
    out = []
    for p in parts:
        m = re.match(r"^(.*?)\s*([\d,\s*]*)$", p)
        name, marks = m.group(1).strip(" *"), m.group(2)
        if not name:
            continue
        if N.has_cjk(name):
            name = name.replace(" ", "")
        out.append({"name": name, "affil": _split_digits(marks, n_aff), "presenter": False,
                    "corresponding": "*" in marks})
    for a in out:
        if a["name"] == speaker or a["name"].replace(" ", "") == speaker.replace(" ", ""):
            a["presenter"] = True
    return out


_CUT = re.compile(r"(?i)[。.,，;；]?\s*(通訊作者|corresponding\s+author|e-?mail).*$")


def _clean_affil(s: str) -> str:
    s = _CUT.sub("", s)
    s = C.strip_pii(s)
    # 地址：「，700301 台南市…號」「，10617 臺北市…號」
    s = re.sub(r"[，,]\s*\d{3,6}\s*\S*[市縣].*$", "", s)
    s = re.sub(r"(?<=\D)[，,]\s*(Dapitan|Dumaguete|Cebu|Taitung|Tsukuba)\b.*$", "", s)
    return C.clean_text(s.strip(" 。.,，;；"))


_SUPS = str.maketrans("¹²³⁴⁵", "12345")
_INST = re.compile(r"大學|學會|協會|中心|管理處|公司|University|Department|Institute|College")


def _keynote_page(lines: list[str], speaker: str) -> dict:
    lines = [l for l in lines if l.strip()]
    if lines and re.fullmatch(r"\s*\d+\s*", lines[-1]):
        lines = lines[:-1]  # 頁碼
    if lines and _HEADER.match(lines[0]):
        lines = lines[1:]
    raw = lines  # 摘要內文保留原字（χ² 等上標）
    # 摘要起點：「摘要／Abstract」標題；沒有標題時，取單位／email 之後第一個縮排段落
    ai = next((i for i, l in enumerate(lines) if _ABS_HEAD.match(l)), None)
    au = next(i for i, l in enumerate(lines) if _author_line(l) or speaker in l)
    if ai is None:
        ai = next(i for i in range(au + 1, len(lines))
                  if len(lines[i].strip()) > 30 and re.match(r"^\s{2,6}\S", lines[i])
                  and not _AFF_START.match(lines[i]) and not C.is_pii_line(lines[i])
                  and not re.search(r"大學|學程|研究會|Institute|College|E-mail", lines[i]))
        body = raw[ai:]
    else:
        body = raw[ai + 1:]
    lines = [l.translate(_SUPS) for l in lines[:ai]]  # 作者、單位的上標「¹」→ 數字
    title_lines = [l.strip() for l in lines[:au]]
    # 作者行可能換行（p52、p63、p68）：接到單位編號或「Affiliation:」為止
    k = au + 1
    while k < ai and not (_MARKS.match(lines[k].strip()) or _AFF_START.match(lines[k])
                          or lines[k].strip().startswith("Affiliation") or _INST.search(lines[k])):
        k += 1
    auth_txt = " ".join(l.strip() for l in lines[au:k])
    head = [l.strip() for l in lines[k:ai] if not l.strip().startswith("Affiliation")]

    # 單位：上標可能單獨一行（在單位文字之前或之後），或寫在行首
    groups: list[list] = []
    pending = None
    for s in head:
        if _MARKS.match(s):
            if groups and not groups[-1][0] and groups[-1][1]:
                groups[-1][0] = s
            else:
                pending = s
            continue
        m = _AFF_START.match(s)
        if m:
            groups.append([m.group(1), [s[m.end():]]])
        elif pending is not None:
            groups.append([pending, [s]])
        elif groups and not re.search(r"[。.]\s*$", groups[-1][1][-1]) and not groups[-1][1][-1].endswith("、"):
            groups[-1][1].append(s)
        else:
            groups.append(["", [s]])
        pending = None
    affs = []
    for mark, txt in groups:
        t = C.join_lines(txt).replace("\n", " ")
        # 一行列多個單位：「國立東華大學…、2 國立台灣大學…、3 行政院…」
        for seg in re.split(r"、\s*(?=\d\s*[" + C.CJK + "A-Z])", t):
            seg = re.sub(r"^\d{1,2}\*?\s*", "", seg)
            v = _clean_affil(seg)
            if v and not re.fullmatch(r"[\d*\s]*", v):
                affs.append(v)
    authors = _parse_authors(auth_txt, len(affs), speaker) if not re.search(r"大學|學系", auth_txt) else []
    if not authors:
        # 林惠真：「東海大學生命科學系 林惠真 終身特聘教授」
        aff = auth_txt.split(speaker)[0].strip()
        authors = [{"name": speaker, "affil": [1], "presenter": True, "corresponding": False}]
        affs = [C.clean_text(aff)]
    if len(affs) == 1:
        for a in authors:
            a["affil"] = a["affil"] or [1]
    elif len(authors) == 1 and not authors[0]["affil"]:
        authors[0]["affil"] = list(range(1, len(affs) + 1))  # 林思民：上標 1–3 各自單獨一行
    for a in authors:
        a["affil"] = sorted(set(a["affil"]))

    # 摘要與關鍵字（王一匡：關鍵字接在內文同一行）
    text, kw = [], []
    for l in body:
        m = _KW.search(l)
        if m or kw:
            if m and not kw:
                if l[:m.start()].strip():
                    text.append(l[:m.start()])
                kw.append(l[m.start():])
            else:
                kw.append(l)
            continue
        if C.is_pii_line(l) and len(l.strip()) < 80:
            continue
        text.append(l)
    paras, cur = [], []
    base = min((len(l) - len(l.lstrip()) for l in text), default=0)
    for l in text:
        if cur and base + 2 <= len(l) - len(l.lstrip()) <= base + 8 and not re.match(r"^\s*\(?\d", l):
            paras.append(cur)
            cur = []
        cur.append(l)
    if cur:
        paras.append(cur)
    abstract = "\n".join(C.join_lines(p).replace("\n", " ") for p in paras)
    abstract = re.sub(rf"(?<=[{C.CJK}，。、])[ \t]+(?=[{C.CJK}，。、])", "", abstract)  # 「生態 系」排版空白
    kwt = C.join_lines([x.strip() for x in kw]).replace("\n", " ")
    keywords = C.split_keywords(kwt)
    keywords = [k for k in keywords if k]
    title = C.join_lines(title_lines).replace("\n", " ")
    return {"title": title, "authors": authors, "affiliations": affs,
            "abstract": C.clean_abstract(abstract), "keywords": keywords}


def _keynotes(pages_text) -> list[dict]:
    out = []
    for k in KEYNOTES:
        kind = k.get("kind", "keynote")
        if k["page"] is None:
            out.append(C.record(type=kind, session=k["session"], title=C.clean_title(k["title"]),
                                authors=[{"name": k["speaker"], "affil": [1] if k["affil"] else [], "presenter": True}],
                                affiliations=[k["affil"]] if k["affil"] else [],
                                file=BOOK, page=k["agenda_page"]))
            continue
        p = _keynote_page(pages_text[k["page"] - 1].split("\n"), k["speaker"])
        t = p["title"]
        # 每篇只有一種語言（英文演講的題目、摘要都是英文），放在 title／abstract
        title = C.clean_title(t) if N.has_cjk(t) else C.clean_text(t, tai=False)
        out.append(C.record(type=kind, session=k["session"], title=title,
                            authors=p["authors"], affiliations=p["affiliations"], abstract=p["abstract"],
                            keywords=p["keywords"], file=BOOK, page=k["page"]))
    return out


def extract(cfg) -> list[dict]:
    import pdfplumber
    path = C.raw_web(cfg) / "2022" / BOOK
    pages_text = C.pdf_pages(path, layout=True)
    with pdfplumber.open(str(path)) as pdf:
        out = _listing(pdf, pages_text)
    for r in out:  # 壁報編號 P- 為競賽組、N- 為一般組
        if r.get("type") == "poster" and r.get("code"):
            r["competition"] = r["code"].startswith("P-")
    return out + _keynotes(pages_text)
