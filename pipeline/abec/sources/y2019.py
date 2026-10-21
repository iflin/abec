"""2019（第 30 屆，臺灣大學，2019-01-21～22）：摘要集 PDF 一份，議程表與摘要都在裡面。

來源：`網路資料/2019/2019動行研討會摘要集-2019CABE.pdf`（344 頁，Word 轉出，有文字層）。

版面：
  * p.6 總議程；p.8–21 口頭議程表（每場一個表格：時間｜編號｜報告者｜題目，表格上方是
    「動物行為 I－203教室」這類場次標題）；p.23–36 壁報議程表（編號｜報告者｜題目，
    表格上方是組別名稱）。議程表以 pdfplumber 的表格抽取讀出；報告者欄旁的小圖示是
    「參與競賽者」（向量圖形，以表格列範圍內有沒有曲線判斷）。「姓名粗體：大會邀請講者」
    的粗體是描邊仿粗體，文字層看不出來，不輸出。
  * p.46–47 開幕／閉幕演講（keynote，沒有編號）。
  * p.48–152 口頭、p.153–168 林務局專區（頁首「農委會專區」，摘要頁沒有編號，依頁序對回
    議程的 01–16）、p.169–344 壁報。每頁一篇，頁首印「口頭報告／壁報展示」，左上角是
    Arial 粗體的編號。少數跨頁：續頁沒有編號；續頁若以大字題目開頭（p.106、p.148）是
    同一篇的英文版（題目、作者、摘要），否則是摘要續文（p.170、p.263）。

每篇：編號 → 題目（16pt，中文與英文題目都可能有，順序不定）→ 作者（上標數字為單位編號，
* 為報告者，見 STAR）→ 單位（「1. …」「¹…」或不編號；中文單位後常接括號英文翻譯）→
（通訊作者 email 行，丟掉）→ 摘要（以較大的段距與整行寬度判斷起點）→ 關鍵字。

文字以 pdfplumber 逐字讀取：上標（字級小於行主字級 80%）的數字轉成上標字元再交給
common.split_authors／單位解析，避免 pdftotext 把上標排到別行。p.58 的上標用 Cambria Math
字形（cid:2869/2870），在這裡直接對成 1、2。

中文版之後同頁再接英文題目、作者、摘要（PO2、PC8、PP40）也視為英文版。

SourceRecord 以外另附議程資訊：date、time、room（口頭）、competition（參與競賽圖示）、
agenda_presenter、agenda_title、agenda_page；開閉幕演講附 date、time、room。
議程的報告者能在作者中找到時，以議程為準標記 presenter（見 STAR）。

已知原始檔問題：
  * PB29 那一頁下半另有一篇沒有編號、不在議程的英文摘要（Wu, Chen & Wang，Microphysogobio
    親緣地理），內文以「In this study,……」截斷。作者人數與本篇不同，另立一筆
    （flags：code_missing_in_source、not_in_agenda、abstract_truncated_in_source）。
  * PB1、PC16、PC35、PP23、PPE2：作者標到第 2、3 個單位，單位卻只列 1 個
    （flag "affiliation_list_incomplete_in_source"）。
  * 議程 OE4 時間印成 14:50-14:05（改為 13:50-14:05）；p.16–18 有幾處「09:20:09:35」。
  * 議程與摘要集都把兩篇編成 OP24（族群與群聚生態 IV 的李坤璋、V 的潘若虞），依出現順序對應，
    第二篇加 flag "duplicate_code_in_source"。
  * OB21 的摘要頁印成「O21」，以議程編號為準。
  * OE3（錢昶勳）議程註明「取消」，摘要仍在，加 flag "cancelled_in_agenda"。
  * 議程的 OC28 不存在（保育生態 VI 從 OC29 開始）。
"""

from __future__ import annotations

import re
import statistics

from . import common as C
from .. import normalize as N
from .y2021 import _clean_affil, _split_title

YEAR = 2019
ABSTRACT_LEVEL = "digital"
# 作者名旁 * 多半與議程報告者一致（中文姓名可比對的 217 篇中 189 篇），視為報告者；
# 議程報告者能在作者中找到時改以議程為準（* 標在通訊作者的約 11 篇因此更正）。
# 少數摘要另以 ** 標通訊作者（PO8），** 不算報告者。
STAR = "presenter"
MATCH_BY_CODE = False

PDF = "2019動行研討會摘要集-2019CABE.pdf"

ORAL_AGENDA = range(8, 22)     # PDF 頁（1 起算）
POSTER_AGENDA = range(23, 37)
ABSTRACT_FROM = 46
DAY1_LAST_PAGE = 14            # 口頭議程 p.8–14 為 1/21，p.16–21 為 1/22

LABEL_TYPE = {"口頭報告": "oral", "壁報展示": "poster", "農委會專區": "oral", "開幕演講": "keynote", "閉幕演講": "keynote"}
KEYNOTE = {
    "開幕演講": {"date": "2019-01-21", "time": "11:10-12:00", "room": "普通教室101-103"},
    "閉幕演講": {"date": "2019-01-22", "time": "15:00-16:00", "room": "普通教室102-103"},
}
TIME_FIX = {"OE4": "13:50-14:05"}  # 議程印成 14:50-14:05
CODE_FIX = {"O21": "OB21"}  # 摘要頁印錯，議程（p.21）為 OB21 呂佩倫
CID_FIX = {"(cid:2869)": "1", "(cid:2870)": "2"}  # p.58 Cambria Math 上標

_CODE = re.compile(r"^(?:O|P)[A-Z]{0,2}\d{1,2}$")
_KW = re.compile(r"^\s*[【\[(（]?\s*(關\s*鍵\s*[字詞語](?:\s*詞)?|key\s*-?\s*words?)\s*[】\])）]?", re.I)
_ABS_HEAD = re.compile(r"^\s*(摘\s*要|abstract|ABSTRACT)\s*[:：]?\s*", re.I)
_PII = re.compile(r"(?i)@|e-?mail|電子信箱|通訊作者|corresponding")
_SUPD = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_INST = re.compile(
    r"大學|學院|研究所|學系|研究院|研究中心|中心|博物館|水族館|試驗所|試驗場|繁殖場|管理處|管理局|林務局|動物園|"
    r"協會|學會|研究會|基金會|社團法人|公司|工作室|顧問|創辦人|負責人|國家公園|部落|農場|國小|國中|高中|中學|"
    r"[系所處局署館院]$|[系所處局署館院][(（]|"
    r"(?i:department|universit|institut|college|school|museum|academ|center|centre|program|laborator|bureau|"
    r"society|ltd|inc\.|company|council|zoo\b|aquarium|station|agency|foundation|ministry|division|"
    r"faculty|graduate|research|national\s|biodiversity|consult)")


# ---------- 逐字讀取，組成行 ----------

def _is_cjk(ch: str) -> bool:
    return bool(re.match(f"[{N.CJK}，。、；：！？（）「」]", ch))


class Line:
    __slots__ = ("chars", "top", "bottom", "x0", "x1", "size", "text", "stext", "fonts")

    def __init__(self, chars):
        self.chars = sorted(chars, key=lambda c: c["x0"])
        big = [c for c in self.chars if c["text"].strip()] or self.chars
        self.size = max(c["size"] for c in big)
        main = [c for c in big if c["size"] >= self.size * 0.8] or big
        self.top = min(c["top"] for c in main)
        self.bottom = max(c["bottom"] for c in main)
        self.x0 = min(c["x0"] for c in big)
        self.x1 = max(c["x1"] for c in big)
        self.fonts = {c["fontname"].split("+")[-1] for c in big}
        self.text = self._render(False)
        self.stext = self._render(True)

    def _render(self, sup: bool) -> str:
        out, prev = [], None
        for c in self.chars:
            t = c["text"]
            if not t.strip():
                if out and out[-1] != " ":
                    out.append(" ")
                prev = None
                continue
            small = c["size"] < self.size * 0.8
            if sup and small:
                if t.isdigit():
                    t = t.translate(_SUPD)
                elif t in "，,.":
                    t = ","
                elif re.fullmatch("[a-h]", t):
                    # 上標字母單位編號（OB13：Leeª、ªDepartment）→ 依字母序轉成數字
                    t = str(ord(t) - 96).translate(_SUPD)
            if prev is not None and out and out[-1] != " ":
                gap = c["x0"] - prev["x1"]
                if not (_is_cjk(prev["text"]) and _is_cjk(t)) and gap > 0.18 * min(c["size"], prev["size"]) \
                        and not (sup and small):
                    out.append(" ")
            out.append(t)
            prev = c
        return re.sub(r"\s+", " ", "".join(out)).strip()


def _page_lines(page) -> tuple[list[Line], str | None]:
    """回傳 (內容行, 左上角編號)。頁首標籤與頁碼仍留在行中（呼叫端處理）。"""
    chars = []
    code_chars = []
    for c in page.chars:
        c = dict(c)
        c["text"] = N.fold_compat(CID_FIX.get(c["text"], c["text"]))
        if c["text"].startswith("(cid:"):
            continue
        if "Arial-Bold" in c["fontname"] and c["top"] < 140:
            code_chars.append(c)
            continue
        chars.append(c)
    code = "".join(c["text"] for c in sorted(code_chars, key=lambda c: c["x0"])).strip() or None
    big = sorted([c for c in chars if c["size"] >= 9.5 or not c["text"].strip()], key=lambda c: (c["bottom"], c["x0"]))
    small = [c for c in chars if c["size"] < 9.5 and c["text"].strip()]
    groups: list[list] = []
    for c in big:
        if groups and abs(groups[-1][0] - c["bottom"]) <= 3.5:
            groups[-1][1].append(c)
        else:
            groups.append([c["bottom"], [c]])
    groups = [g for g in groups if any(x["text"].strip() for x in g[1])]
    for c in small:
        mid = (c["top"] + c["bottom"]) / 2
        best, bd = None, None
        for g in groups:
            top = min(x["top"] for x in g[1] if x["text"].strip())
            if top - 4 <= mid <= g[0] + 1:
                d = abs(g[0] - c["bottom"])
                if bd is None or d < bd:
                    best, bd = g, d
        if best is None:
            groups.append([c["bottom"], [c]])
        else:
            best[1].append(c)
    lines = [Line(g[1]) for g in groups]
    lines.sort(key=lambda l: l.top)
    # 只有標記的行（「*」「∗」排得比姓名高一點）：併入下一行
    merged = []
    for l in lines:
        if merged and re.fullmatch(r"[*＊∗#0-9⁰¹²³⁴⁵⁶⁷⁸⁹,\s]+", merged[-1].stext) and l.top - merged[-1].bottom < 4 \
                and merged[-1].bottom > l.top - 12:
            prev = merged.pop()
            l = Line(l.chars + prev.chars)
        merged.append(l)
    lines = merged
    # 編號沒用 Arial 粗體、和題目排在同一行（PO3：「PO³ 在不同區域…」）
    if not code:
        for i, l in enumerate(lines[:3]):
            m = re.match(r"^([OP][A-Z]{0,2})\s*([0-9⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2})\s+(?=\S)", l.stext)
            if m and l.top > 45:
                code = m.group(1) + m.group(2).translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789"))
                n = len(re.sub(r"\s", "", m.group(0)))
                ink = [c for c in l.chars if c["text"].strip()]
                lines[i] = Line([c for c in l.chars if c not in ink[:n]])
                break
    return lines, code


# ---------- 議程 ----------

def _agenda(pdf) -> list[dict]:
    out = []
    for pno in list(ORAL_AGENDA) + list(POSTER_AGENDA):
        page = pdf.pages[pno - 1]
        oral = pno in ORAL_AGENDA
        words = page.extract_words(keep_blank_chars=True, x_tolerance=1.5, extra_attrs=["size"])
        icons = [((o["x0"] + o["x1"]) / 2, (o["top"] + o["bottom"]) / 2) for o in page.curves]
        for t in page.find_tables():
            x0, top, x1, _ = t.bbox
            # 表格上方最近的一行文字：場次（口頭）或組別（壁報）
            # 左側直排的「SESSION I」字母不算（在表格左緣之外）
            above = [w for w in words if top - 45 < w["bottom"] <= top + 1 and x0 - 10 <= w["x0"] < 330
                     and not re.fullmatch(r"\s*[壁報展示]\s*", w["text"]) and w["size"] < 16
                     and "Poster" not in w["text"]]
            head = None
            if above:
                b = max(w["bottom"] for w in above)
                head = "".join(w["text"] for w in sorted(above, key=lambda w: w["x0"]) if abs(w["bottom"] - b) < 3).strip()
            rows = t.extract()
            for row, robj in zip(rows, t.rows):
                cells = [(c or "").strip() for c in row]
                if oral:
                    if len(cells) < 4:
                        continue
                    tm, code, name, title = cells[:4]
                else:
                    if len(cells) < 3:
                        continue
                    tm, (code, name, title) = None, cells[:3]
                code = code.replace(" ", "")
                if not re.fullmatch(r"[OP][A-Z]{0,2}\d{1,2}|\d{2}", code):
                    continue
                rx0, rtop, rx1, rbot = robj.bbox
                comp = any(rx0 <= x <= rx1 and rtop <= y <= rbot for x, y in icons)
                name = re.sub(r"\s*\n\s*", " ", name).strip(" /")
                # 中文名斷行（「端木茂\n甯」）與排版空白（「石 楷」）
                name = re.sub(f"(?<=[{N.CJK}]) +(?=[{N.CJK}])", "", name)
                session, room = head, None
                if oral and head:
                    m = re.match(r"^(.*?)－(?:(.*)－)?(\S*教室)$", head)
                    if m:
                        session = m.group(1) + (f"－{m.group(2)}" if m.group(2) else "")
                        room = m.group(3)
                tm = re.sub(r"^(\d{1,2}:\d{2})[:\-](\d{1,2}:\d{2})$", r"\1-\2", tm or "") or None
                tm = TIME_FIX.get(code, tm) if oral else tm
                out.append({
                    "code": code, "type": "oral" if oral else "poster", "session": session, "room": room,
                    "date": "2019-01-22" if (not oral or pno > DAY1_LAST_PAGE) else "2019-01-21",
                    "time": tm if oral else "12:40-14:30", "presenter": name,
                    "title": C.join_lines(title.split("\n")), "competition": comp, "page": pno,
                    "cancelled": "取消" in title,
                })
    return out


# ---------- 摘要頁 ----------

def _is_pii(s: str) -> bool:
    return bool(_PII.search(s)) or C.is_pii_line(s)


_PARTICLES = {"de", "da", "van", "von", "der", "la", "le", "del", "dos", "di", "du", "jr.", "jr"}


def _name_line(s: str) -> bool:
    """看起來像作者行：每個片段是 2–5 個漢字的姓名，或幾個英文字的姓名。"""
    t = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹0-9*＊#†∗]", " ", s)
    t = re.sub(r"\band\b|&", ",", t)
    parts = [p.strip(" .") for p in re.split(r"[、，,;；]", t) if p.strip(" .")]
    if not parts:
        return False
    for p in parts:
        if _INST.search(p):
            return False
        if N.has_cjk(p):
            # 「Chien-Hsiang Lin 林千翔」、「端木茂甯」、斷行的「瑞興」
            zh = re.sub(r"[A-Za-z.\-' ]+", "", p)
            if not re.fullmatch(f"[{N.CJK}]{{1,5}}", zh.replace(" ", "")):
                return False
        else:
            words = p.split()
            if len(words) > 5 or not all(re.match(r"[A-Z]", w) or w.lower() in _PARTICLES for w in words):
                return False
    return True


def _is_affil_line(s: str) -> bool:
    s2 = s.strip()
    m = re.match(r"^[⁰¹²³⁴⁵⁶⁷⁸⁹]+\s*[,、，]\s*(.*)$", s2)
    if m and _name_line(m.group(1)):
        return False  # 作者行斷行時上標排到下一行開頭（PPL1：「³, Hsi-Jen Tao 陶錫珍⁴, …」）
    if re.match(r"^[⁰¹²³⁴⁵⁶⁷⁸⁹]|^\d{1,2}\s*[.．、]?\s*\S", s2) and not re.match(r"^\d{3}", s2):
        return True
    if s2.startswith(("(", "（")):
        return True
    return bool(_INST.search(s2)) and not _name_line(s2)


def _split_parts(lines: list[Line]) -> dict:
    """一篇（或其英文版）的行 → 題目行、作者行、單位行、摘要行、關鍵字行。"""
    title, rest = [], list(lines)
    while rest and rest[0].size >= 13.5 and not (title and rest[0].size < title[0].size - 0.5 and (
            _name_line(rest[0].stext) or re.search("[*⁰¹²³⁴⁵⁶⁷⁸⁹]", rest[0].stext))):
        title.append(rest.pop(0))
    if title and N.has_cjk(" ".join(l.text for l in title)):
        # 中文題目下以內文字級排的英文題目（PPE6）
        while rest and not N.has_cjk(rest[0].text) and len(rest[0].text.split()) >= 3 \
                and not _name_line(rest[0].stext) and not re.search("[⁰¹²³⁴⁵⁶⁷⁸⁹*＊∗]", rest[0].stext) \
                and not re.match(r"^[\d(（]", rest[0].text) and not _is_pii(rest[0].text) \
                and not re.search(r"(?i)universit|department|institut|college|academ|museum|bureau", rest[0].text):
            title.append(rest.pop(0))
    if not title:
        # 少數題目與內文同字級（OE5、OC7、OP20）或縮小排入一行（OB12）：作者行之前都是題目
        while rest and not _name_line(rest[0].stext) and not re.search("[⁰¹²³⁴⁵⁶⁷⁸⁹*＊∗]", rest[0].stext) \
                and len(title) < 4:
            title.append(rest.pop(0))
        if not rest:
            rest, title = title, []
    width = max((l.x1 for l in lines), default=500) - min((l.x0 for l in lines), default=72)
    # 內文的左右邊界：多數行（內文）的位置
    left = statistics.median_low([l.x0 for l in lines]) if lines else 72
    right = statistics.median_high([l.x1 for l in lines]) if lines else 500
    body_i = None
    for i, l in enumerate(rest):
        if i == 0:
            continue
        gap = l.top - rest[i - 1].bottom
        if _ABS_HEAD.match(l.text) and (len(l.text) < 15 or re.match(r"^\s*(摘\s*要|abstract)\s*[:：]", l.text, re.I)):
            body_i = i
            break
        if _KW.match(l.text):
            body_i = i
            break
        numbered = re.match(r"^[⁰¹²³⁴⁵⁶⁷⁸⁹(（]|^\d{1,2}\s*[.．)]?\s*[A-Z" + N.CJK + "]", l.stext)
        if gap >= 13 and (l.x1 - l.x0) >= 0.6 * width and not _is_pii(l.text) and not numbered \
                and (l.x1 >= right - 25 or l.x0 <= left + 30) \
                and not (_INST.search(l.text) and _block_len(rest, i) < 3):
            body_i = i
            break
        # 中文摘要緊接在單位之後、沒有空行（OB11）：整行寬、靠左、不像單位
        if (l.x1 - l.x0) >= 0.85 * width and l.x0 <= left + 30 and N.has_cjk(l.text) and not numbered \
                and not _is_pii(l.text) and not _INST.search(l.text) and len(l.text) > 30:
            body_i = i
            break
    if body_i is None:
        body_i = next((i for i, l in enumerate(rest) if i and (l.x1 - l.x0) >= 0.8 * width
                       and not re.search("[⁰¹²³⁴⁵⁶⁷⁸⁹]", l.stext) and not _name_line(l.stext)
                       and not re.match(r"^\d{1,2}\s*[.．)]", l.stext)), len(rest))
    head, body = rest[:body_i], rest[body_i:]
    if body and _ABS_HEAD.match(body[0].text) and len(body[0].text) < 15:
        rem = _ABS_HEAD.sub("", body[0].text)
        body = body[1:] if not rem.strip() else body
    kw, txt = [], []
    in_kw = False
    for j, l in enumerate(body):
        if _KW.match(l.text):
            in_kw = True
        elif in_kw and j and l.top - body[j - 1].bottom > 14 and txt == []:
            in_kw = False  # 關鍵字在摘要前（OC11）：空行後回到內文
        if in_kw:
            if _is_pii(l.text):
                break
            kw.append(l)
        else:
            txt.append(l)
    return {"title": title, "head": head, "body": txt, "kw": kw}


def _block_len(lines: list[Line], i: int) -> int:
    """從第 i 行起，行距正常（沒有空行）的連續行數。"""
    n = 1
    while i + n < len(lines) and lines[i + n].top - lines[i + n - 1].bottom < 13:
        n += 1
    return n


def _join_title(lines: list[Line]) -> list[str]:
    out = []
    for l in lines:
        t = re.sub(r"^\s*Title\s*[:：]\s*", "", l.text)
        # 排版撐開的題目（「1 0 7 年 度 外 來…」）
        t = re.sub(r"(?<![\w.])(\d(?: \d)+)(?=\s|[" + N.CJK + r"]|$)", lambda m: m.group(1).replace(" ", ""), t)
        out.append(t)
    return out


def _authors(lines: list[str]):
    """作者行（已轉上標字元）→ (中文作者, 英文作者)。"""
    # 先把斷行接回（「…、Duncan J.」+「Irschick⁶」、「…、林」+「瑞興¹」），再依文字分中英
    logical: list[list[str]] = []
    for s in lines:
        if logical:
            prev = logical[-1][-1].rstrip()
            ends_mark = re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹*＊∗†]$", prev)
            same = N.has_cjk(prev[-1:]) == N.has_cjk(s.strip()[:1])
            if (not ends_mark and same) or re.search(r"[、，,]$", prev) or re.match(r"^\s*[⁰¹²³⁴⁵⁶⁷⁸⁹,、]", s):
                logical[-1].append(s)
                continue
        logical.append([s])
    lines = [_join_names(g) for g in logical]
    zh_lines = [s for s in lines if N.has_cjk(s)]
    en_lines = [s for s in lines if not N.has_cjk(s)]
    zh = _parse_authors(_join_names(zh_lines)) if zh_lines else []
    en = _parse_authors(_join_names(en_lines)) if en_lines else []
    # 中英並列的姓名（「許智惟*(Jhih-Wei Hsu)」「Chien-Hsiang Lin 林千翔¹*」）已在 _parse_authors 拆出 en
    if zh and all(a.get("en") for a in zh):
        en = [{"name": a["en"], "affil": a["affil"], "presenter": a["presenter"]} for a in zh]
    for a in zh:
        a.pop("en", None)
    for a in en:
        a.pop("en", None)
    if not zh:
        zh, en = en, []
    if en and len(en) == len(zh):
        # 英文作者行常不標上標：沿用中文作者的編號與報告者
        en = [{**e, "affil": e["affil"] or z["affil"], "presenter": e["presenter"] or z["presenter"]}
              for e, z in zip(en, zh)]
    elif en and zh and len(en) != len(zh):
        en = []
    return zh, en


def _join_names(lines: list[str]) -> str:
    s = ""
    for l in lines:
        if s and not re.search(r"[、，,]\s*$", s) and not re.match(r"^\s*[⁰¹²³⁴⁵⁶⁷⁸⁹,]", l):
            # 斷行的姓名（「…、林」+「瑞興 1」「Chih-hao」+「Hsieh3」）直接接上
            if N.has_cjk(s[-1:]) and N.has_cjk(l[:1]):
                s += l
                continue
            s += " " + l
        else:
            s += l if re.match(r"^\s*[⁰¹²³⁴⁵⁶⁷⁸⁹,]", l) or not s else " " + l
    return s


_LATIN_NAME = r"[A-Z][A-Za-z\-']*(?:[ ,]+[A-Za-z][A-Za-z\-']*){1,3}"
_PAIR = re.compile(rf"^([{N.CJK}]{{2,5}})\s*[(（]\s*({_LATIN_NAME})\s*[)）]$")


def _parse_authors(s: str) -> list[dict]:
    s = s.replace("∗", "*").replace("＊", "*")
    s = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+(?:\s*,\s*[⁰¹²³⁴⁵⁶⁷⁸⁹]+)*", lambda m: " " + m.group(0).translate(
        str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")).replace(" ", "") + " ", s)
    s = re.sub(r"\s+(?=[,*、，])", "", s)
    # 「林文隆 1、2、吳雪如 1、2」：頓號夾在數字之間是編號分隔
    s = re.sub(r"(?<=\d)\s*、\s*(?=\d)", ",", s)
    s = s.replace("**", "†")  # PO8：** 是通訊作者，不是報告者
    if N.has_cjk(s):
        # 中英並列 → 「中文名(English Name)標記」
        # 「Chien-Hsiang Lin 林千翔1*」
        s = re.sub(rf"(?<![A-Za-z])({_LATIN_NAME})\s+([{N.CJK}]{{2,5}})(?=[\s\d,*†]*(?:[,、，]|$))", r"\2(\1)", s)
        s = re.sub(rf"(?<=[{N.CJK}])\s+(?=\d)", "", s)
        # 「陳胤愷 Yin-Kai Chen1*、李佩珍 Pei-Jen Shaner1」
        s = re.sub(rf"([{N.CJK}]{{2,5}})\s+({_LATIN_NAME}?)\s*([\d,]*[*†]?)(?=\s*(?:[、，]|$))",
                   lambda m: f"{m.group(1)}({m.group(2)}){m.group(3)}", s)
        # 「諶慧恩* CHEN,HUI-EN 程一駿 Cheng, I-Jiunn」
        s = re.sub(rf"([{N.CJK}]{{2,5}})([\d,*†]*)\s+({_LATIN_NAME})(?=\s*(?:[{N.CJK}]|[、，]|$))",
                   lambda m: f"{m.group(1)}({m.group(3)}){m.group(2)}、", s)
        # 「許智惟* (Jhih-Wei Hsu)*」：標記移到括號後
        s = re.sub(rf"([{N.CJK}]{{2,5}})\s*([\d,*†]*)\s*([(（][^)）]*[)）])([\d,*†]*)",
                   lambda m: m.group(1) + m.group(3) + (m.group(4) or m.group(2)), s)
        # 括號內的逗號不是分隔
        s = re.sub(r"[(（][^)）]*[)）]", lambda m: m.group(0).replace(",", " ").replace("，", " "), s)
        s = re.sub(r"、\s*(?=、|$)", "", s)
        # 中文模式下，括號內英文名的空白不能拿來切人：先換成不換行空白
        s = re.sub(r"[(（][^)）]*[)）]", lambda m: m.group(0).replace(" ", "\u00a0"), s)
    else:
        # 「Pang-Yu Liu 1 Shu-Ping Wu1,2」：以上標分隔的英文作者
        s = re.sub(r"(?<=[a-z.])\s*(\d+(?:,\d+)*[*†]?)\s+(?=[A-Z])", r"\1, ", s)
    if not N.has_cjk(s) and "、" in s:
        # 「Jia-Syuan, Chen1*、Shu, Fang2」：頓號分人、逗號在姓名中
        out = []
        for p in s.split("、"):
            a = C.split_authors(p.replace(",", " ", 1) if re.match(r"^[A-Za-z\- ]+,\s*[A-Za-z]", p) else p)
            out += a
        authors = out
    else:
        authors = C.split_authors(s)
    # 「Po-An, Chen¹*, Shao-Pin, Yo¹」：名、姓以逗號分開 → 兩兩合併
    if not N.has_cjk(s) and len(authors) >= 2 and len(authors) % 2 == 0 \
            and all(" " not in a["name"].strip() for a in authors) \
            and all(not (a["affil"] or a["presenter"]) for a in authors[0::2]) \
            and all(a["affil"] or a["presenter"] for a in authors[1::2]):
        authors = [{**b, "name": f'{a["name"]} {b["name"]}'} for a, b in zip(authors[0::2], authors[1::2])]
    out = []
    for a in authors:
        name = a["name"].replace("\u00a0", " ").strip(" ,，、#†")
        name = re.sub(r"\s+", " ", name)
        name = re.sub("[Ａ-Ｚａ-ｚ]", lambda m: chr(ord(m.group(0)) - 0xFEE0), name)  # 全形英文字母（PB6「Ｙi-Tsen」）
        if not name or name.lower() == "and":
            continue
        rec = {"name": name, "affil": a["affil"], "presenter": a["presenter"]}
        m = _PAIR.match(name)
        if m:
            rec["name"], rec["en"] = m.group(1), re.sub(r"\s*,\s*|\s+", " ", m.group(2)).strip()
        out.append(rec)
    return out


def _affiliations(lines: list[Line]) -> tuple[list[str], set[int]]:
    """單位行 → (依編號排列的單位, 只標通訊作者的編號)。"""
    items: list[list] = []   # [編號 or None, [文字]]
    pii_nums: set[int] = set()
    pieces = []
    for l in lines:
        s = l.stext.strip()
        if not s:
            continue
        mp = re.match(r"^\s*([⁰¹²³⁴⁵⁶⁷⁸⁹]+|\d{1,2})\s*[.．、)]?\s*\*?\s*(?:通訊作者|e-?mail|corresponding)", s, re.I)
        if mp:
            pii_nums.add(int(mp.group(1).translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789"))))
            continue
        if _is_pii(s) and not _INST.search(re.split(r"(?i)e-?mail|通訊作者|@", s)[0]):
            continue
        s = re.sub(r"[(（]\s*通訊作者\s*[)）]", "", s).replace("∗", "").replace("＊", "")
        # 編號排在單位後面（「臺灣野鳥協會¹」）
        m = re.match(r"^([^⁰¹²³⁴⁵⁶⁷⁸⁹]*\S)\s*([⁰¹²³⁴⁵⁶⁷⁸⁹]+)$", s)
        if m and not re.match(r"^\d", s):
            s = m.group(2) + m.group(1)
        # 一行裡有兩個單位（「…學系、²特有生物…」「…and ³Center for…」「…學系 2 嘉南…」「…學系 2.京太郎潛水」）
        s = re.sub(r"(?<=\S)\s*(?:[、，,;；]\s*|\s+and\s+)?([⁰¹²³⁴⁵⁶⁷⁸⁹]+)\s*(?=[A-Z" + N.CJK + "])", "\x00\\1", s)
        s = re.sub(rf"(?<=[{N.CJK}])(?:\s+|\s*[、，]\s*)(\d{{1,2}})\s*[.．]?\s*(?=[{N.CJK}])", "\x00\\1 ", s)
        pieces += [x for x in s.split("\x00") if x.strip()]
    for s in pieces:
        m = re.match(r"^([⁰¹²³⁴⁵⁶⁷⁸⁹]+)\s*[.．、]?\s*(.*)$", s) or \
            re.match(r"^(\d{1,2})\s*[.．、)]?\s*(?=[A-Za-z" + N.CJK + r"(（])(.*)$", s)
        if m and m.group(2).strip():
            num = int(m.group(1).translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")))
            if _is_pii(m.group(2)) and not _INST.search(m.group(2)):
                pii_nums.add(num)  # 「3.通訊作者 t43013@…」：編號只是通訊作者標記
                continue
            if items and items[-1][0] == num:
                # 同一編號兩個單位（OP11：「³Department of … and ³ Center for …」）
                items[-1][1].append("; " + m.group(2))
                continue
            items.append([num, [m.group(2)]])
            continue
        if m:  # 只有上標編號的一行：下一行是內容
            num = int(m.group(1).translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")))
            items.append([num, []])
            continue
        if items and not items[-1][1]:
            items[-1][1].append(s)
            continue
        if items:
            prev = " ".join(items[-1][1])
            cont = (N.has_cjk(prev) == N.has_cjk(s)) and (
                items[-1][0] is not None or re.match(r"^([a-z]|University\b|Academ|Sinica)", s)
                or re.search(r"[,，]\s*$|\b(?:and|of|&)$", prev))
            if cont:
                items[-1][1].append(s)
                continue
        items.append([None, [s]])
    has_zh = any(N.has_cjk(" ".join(t)) for _, t in items)
    vals: dict[int, str] = {}
    for num, text in items:
        txt = " ".join(text).replace(" ; ", "; ").strip()
        if not txt:
            continue
        if has_zh and not N.has_cjk(txt) and num is None:
            continue  # 中文單位的英文翻譯（「(Department of …)」「Department of …」）
        if N.has_cjk(txt):
            # 「國立中興大學生命科學系(Deperment of Life Sciences, …)」→ 去掉括號英文
            txt = re.sub(r"\s*[(（][^)）" + N.CJK + r"]*[)）]?\s*$", "", txt)
        v = _clean_affil([txt])
        if v and not N.has_cjk(v):
            # 英文地址殘段（「No.1, Roosevelt」「Taiwan 106 17」）
            parts = [p for p in v.split(", ") if not re.match(r"^(No\.?\s*\d|Sec\.?\s*\d)|^Roosevelt$|\b(Road|Rd\.)$", p)]
            v = re.sub(r"\s+\d{3}(\s+\d{2})?$", "", ", ".join(parts))
        if not v:
            continue
        k = num if num is not None and num not in vals else (max(vals) + 1 if vals else 1)
        vals[k] = v
    return [C.clean_text(vals[k]) for k in sorted(vals)], pii_nums


def _paragraphs(lines: list[Line]) -> list[str]:
    if not lines:
        return []
    left = min(l.x0 for l in lines)
    right = max(l.x1 for l in lines)
    width = right - left
    gaps = [b.top - a.bottom for a, b in zip(lines, lines[1:]) if 0 < b.top - a.bottom < 30]
    norm = statistics.median(gaps) if gaps else 6
    out, prev = [], None
    for l in lines:
        t = l.text
        if prev is not None:
            new_page = l.top < prev.top
            gap = l.top - prev.bottom
            # 段落：段距加大、首行縮排，或上一行是句末短行（不縮排的英文段落，OE5）
            short_end = prev.x1 < right - 0.25 * width and re.search(r"[。．.!?！？:：]$", prev.text)
            if (not new_page and gap > norm + 7) or l.x0 > left + 14 or short_end:
                out.append("")
        out.append(t)
        prev = l
    return out


def _abstract(lines: list[Line]):
    lines = [l for l in lines if not _is_pii(l.text)]
    if not lines:
        return None, None
    paras = C.join_lines(_paragraphs(lines)).split("\n")
    if paras:
        paras[0] = _ABS_HEAD.sub("", paras[0], count=1) if re.match(r"^\s*(摘\s*要|abstract)\s*[:：]", paras[0], re.I) else paras[0]
    # 中英摘要同頁：前段中文、後段英文
    zh, en = [], []
    for p in paras:
        if en or (zh and not N.has_cjk(p) and len(p) > 200 and sum(N.has_cjk(x) for x in zh) == len(zh)):
            en.append(p)
        else:
            zh.append(p)
    a = C.clean_abstract(_tight("\n".join(zh)))
    b = C.clean_abstract(_tight("\n".join(en))) if en else None
    return a, b


_FWP = "，。、；：！？（）「」『』"


def _tight(t: str) -> str:
    t = re.sub(f"(?<=[{N.CJK}{_FWP}])[ \t]+(?=[{_FWP}])", "", t)
    t = re.sub(f"(?<=[{_FWP}])[ \t]+(?=[{N.CJK}{_FWP}A-Za-z])", "", t)
    return t


def _keywords(lines: list[Line]):
    kz, ke = [], []
    groups: list[list[str]] = []
    for l in lines:
        if _KW.match(l.text) or not groups:
            groups.append([l.text])
        else:
            groups[-1].append(l.text)
    for g in groups:
        txt = C.join_lines(g).replace("\n", " ")
        txt = re.sub(r"^\s*關\s*鍵\s*語", "關鍵字", txt)
        bilingual = re.match(r"^\s*關\s*鍵\s*[字詞]\s*[(（]\s*key", txt, re.I)
        txt = re.sub(r"^\s*關\s*鍵\s*[字詞]\s*[(（]\s*key\s*-?\s*words?\s*[)）]\s*", "關鍵字", txt, flags=re.I)
        vals = C.split_keywords(txt)
        if bilingual:
            kz += vals
        elif re.match(r"\s*[【\[(（]?\s*key", txt, re.I):
            ke += vals
        else:
            kz += vals
    return kz, ke


def _parse(parts: list[dict], meta: dict) -> dict:
    main = parts[0]
    title, title_en = _split_title(_join_title(main["title"]))
    au_lines, af_lines = _split_head(main["head"])
    authors, authors_en = _authors(au_lines)
    affiliations, pii_nums = _affiliations(af_lines)
    for a in authors + authors_en:
        a["affil"] = [x for x in a["affil"] if x not in pii_nums]
    return _finish(parts, meta, title, title_en, authors, authors_en, affiliations)


def _split_head(head: list[Line]) -> tuple[list[str], list[Line]]:
    """題目之後、摘要之前的行 → (作者行文字, 單位行)。"""
    head = [l for l in head if l.stext.strip()]
    au_lines, af_lines = [], []
    for i, l in enumerate(head):
        s = l.stext
        if _is_pii(s) and not _INST.search(s):
            if re.match(r"^\s*([⁰¹²³⁴⁵⁶⁷⁸⁹]+|\d{1,2})\s*[.．、)]?\s*\*?\s*(?:通訊作者|e-?mail|corresponding)", s, re.I):
                af_lines.append(l)  # 編號的通訊作者行：交給 _affiliations 記下編號
            continue
        if i == 0 and _name_line(s):
            au_lines.append(s)
        elif not af_lines and not _is_affil_line(s):
            au_lines.append(s)
        elif af_lines and _name_line(s) and not _is_affil_line(s) \
                and not any(N.has_cjk(a) == N.has_cjk(s) for a in au_lines):
            # OP14：英文作者、英文單位、中文作者、中文單位
            au_lines.append(s)
        else:
            af_lines.append(l)
    return au_lines, af_lines


def _finish(parts, meta, title, title_en, authors, authors_en, affiliations) -> dict:
    main = parts[0]
    nmax = len(affiliations)
    for a in authors + authors_en:
        # 「陳宛均 12 *」：多位數上標其實是 1,2
        if nmax < 10 and any(x > nmax for x in a["affil"]):
            a["affil"] = [int(d) for x in a["affil"] for d in str(x)]
    body = list(main["body"])
    abstract, abstract_en = _abstract(body)
    kz, ke = _keywords(main["kw"])
    flags = []
    for p in parts[1:]:
        # 英文版：題目、作者、摘要
        t2, t2en = _split_title(_join_title(p["title"]))
        t2 = t2en or t2
        if t2 and not N.has_cjk(t2) and not title_en and N.has_cjk(title or ""):
            title_en = t2
        a2, _ = _authors(_split_head(p["head"])[0])
        if a2 and not authors_en and len(a2) == len(authors) and any(N.has_cjk(a["name"]) for a in authors) \
                and not any(N.has_cjk(a["name"]) for a in a2):
            authors_en = [{**e, "affil": e["affil"] or z["affil"], "presenter": e["presenter"] or z["presenter"]}
                          for e, z in zip(a2, authors)]
        x, y = _abstract(p["body"])
        x = x if x else y
        if x and not N.has_cjk(x) and N.has_cjk(abstract or ""):
            abstract_en = x
        elif x:
            abstract = (abstract + "\n" + x) if abstract else x
        k1, k2 = _keywords(p["kw"])
        if N.has_cjk(abstract or "") and k1 and not any(N.has_cjk(k) for k in k1):
            ke += k1
        else:
            kz += k1
        ke += k2
    mx = max((x for a in authors for x in a["affil"]), default=0)
    if mx > len(affiliations):
        flags.append("affiliation_list_incomplete_in_source")  # 作者標到第 3 個單位、單位只列 1 個（PB1、PC16…）
    # 只有英文摘要：關鍵字就是唯一語言的關鍵字
    if abstract and not N.has_cjk(abstract) and ke and not kz:
        kz, ke = ke, []
    return C.record(code=meta.get("code"), type=meta.get("type"), session=meta.get("session"),
                    title=title, title_en=title_en, authors=authors, authors_en=authors_en,
                    affiliations=affiliations, abstract=abstract, abstract_en=abstract_en,
                    keywords=kz, keywords_en=ke, file=PDF, page=meta["page"], flags=flags)


def _pages(pdf):
    """摘要頁 → 依篇分組：[(標籤, 編號, 頁碼, [各部分])]。第一部分是本文，其餘是英文版。"""
    entries = []
    for pno in range(ABSTRACT_FROM, len(pdf.pages) + 1):
        page = pdf.pages[pno - 1]
        lines, code = _page_lines(page)
        label = None
        if lines and lines[0].top < 45:
            label = lines.pop(0).text.replace(" ", "")
        lines = [l for l in lines if not (l.top > page.height * 0.88 and re.fullmatch(r"\d{1,3}", l.text))]
        if not lines:
            continue
        if code and not _CODE.match(code):
            code = None
        # 同一頁後半又出現大字題目：中文版之後接英文版（PO2）
        segs: list[list[Line]] = [[]]
        for l in lines:
            if len(segs[-1]) >= 5 and l.size >= 13.5 and segs[-1][-1].size < 13.5:
                segs.append([])
            segs[-1].append(l)
        first, more = segs[0], segs[1:]
        is_new = bool(code) or label in ("開幕演講", "閉幕演講") or (label == "農委會專區" and first[0].size >= 13.5)
        if is_new or not entries:
            entries.append([label, code, pno, [_split_parts(first)]])
        elif first[0].size >= 13.5:
            entries[-1][3].append(_split_parts(first))       # 續頁是英文版（OC23、OB17）
        else:
            # 續頁是摘要續文（PC1、PP18）
            last = entries[-1][3][-1]
            k = next((i for i, l in enumerate(first) if _KW.match(l.text)), None)
            if last["kw"]:
                last["kw"].extend(first)
            else:
                last["body"].extend(first if k is None else first[:k])
                if k is not None:
                    last["kw"].extend(l for l in first[k:] if not _is_pii(l.text))
        for seg in more:
            entries[-1][3].append(_split_parts(seg))
    return entries


def _presenter_from_agenda(rec: dict, who: str) -> None:
    """議程的報告者是中文姓名、且在作者中找得到時，以議程為準標記報告者
    （約 1/20 的摘要把 * 標在通訊作者，如 PC4 黃大駿）。找不到時保留 * 標記。"""
    key = lambda n: N.fold_compat(n).translate(N.VARIANTS).replace(" ", "")
    names = {key(x) for x in re.split(r"\s*/\s*", who or "") if N.has_cjk(x)}
    hits = [i for i, a in enumerate(rec["authors"]) if key(a["name"]) in names]
    if not hits:
        return
    for i, a in enumerate(rec["authors"]):
        a["presenter"] = i in hits
    if len(rec["authors_en"]) == len(rec["authors"]):
        for i, a in enumerate(rec["authors_en"]):
            a["presenter"] = i in hits


def extract(cfg) -> list[dict]:
    import pdfplumber

    path = C.raw_web(cfg) / "2019" / PDF
    with pdfplumber.open(str(path)) as pdf:
        agenda = _agenda(pdf)
        entries = _pages(pdf)
    by_code: dict[str, list[dict]] = {}
    for a in agenda:
        by_code.setdefault(a["code"], []).append(a)
    used = set()
    out = []
    forestry = iter(a for a in agenda if re.fullmatch(r"\d{2}", a["code"]))
    for label, code, pno, parts in entries:
        kind = LABEL_TYPE.get(label or "", None)
        meta = {"page": pno, "type": kind}
        ag = None
        flags = []
        if label in KEYNOTE:
            meta.update(session=label)
        elif label == "農委會專區":
            ag = next(forestry, None)
        else:
            c = code
            if c in CODE_FIX:
                c = CODE_FIX[c]
                flags.append("code_misprinted_in_source")
            cands = [a for a in by_code.get(c, []) if id(a) not in used]
            if cands:
                ag = cands[0]
                if len(by_code[c]) > 1 and ag is not by_code[c][0]:
                    flags.append("duplicate_code_in_source")
            meta["code"] = c
        if ag is not None:
            used.add(id(ag))
            used.add(ag["code"])
            meta.update(code=ag["code"], session=ag["session"], type=ag["type"])
            if ag["cancelled"]:
                flags.append("cancelled_in_agenda")
        # 附在同頁、作者人數不同的另一篇（PB29 頁下半的 Microphysogobio 摘要，無編號、不在議程）
        n_main = len(_authors(_split_head(parts[0]["head"])[0])[0])
        keep, orphans = [parts[0]], []
        for p in parts[1:]:
            n = len(_authors(_split_head(p["head"])[0])[0])
            (orphans if n_main and n and n != n_main else keep).append(p)
        parts = keep
        rec = _parse(parts, meta)
        rec["flags"] = sorted(set(rec["flags"]) | set(flags))
        if ag is not None:
            _presenter_from_agenda(rec, ag["presenter"])
        # 議程資訊（SourceRecord 以外的補充欄位）
        if ag is not None:
            rec.update(date=ag["date"], time=ag["time"], room=ag["room"], competition=ag["competition"],
                       agenda_presenter=ag["presenter"], agenda_title=ag["title"], agenda_page=ag["page"])
        elif label in KEYNOTE:
            rec.update(KEYNOTE[label])
            if len(rec["authors"]) == 1:
                rec["authors"][0]["presenter"] = True  # 演講者本人
        out.append(rec)
        for p in orphans:
            o = _parse([p], {"page": pno, "type": rec["type"], "session": rec["session"]})
            o["flags"] = ["code_missing_in_source", "not_in_agenda"]
            if (o["abstract"] or "").rstrip().endswith(("……", "...", "…")):
                o["flags"].append("abstract_truncated_in_source")
            out.append(o)
    # 議程有、摘要集沒有的
    for a in agenda:
        if id(a) in used:
            continue
        out.append({**C.record(code=a["code"], type=a["type"], session=a["session"],
                               title=C.clean_title(a["title"]) if N.has_cjk(a["title"]) else None,
                               title_en=None if N.has_cjk(a["title"]) else C.clean_text(a["title"], tai=False),
                               authors=[{"name": a["presenter"], "affil": [], "presenter": True}],
                               file=PDF, page=a["page"], flags=["abstract_missing_in_source"]),
                    "date": a["date"], "time": a["time"], "room": a["room"], "competition": a["competition"],
                    "agenda_presenter": a["presenter"], "agenda_title": a["title"], "agenda_page": a["page"]})
    for r in out:  # 林務局專區的摘要頁沒有編號（依頁序給 01–16），加上前綴以免與其他編號混淆
        if r.get("code") and re.fullmatch(r"\d{2}", r["code"]):
            r["code"] = f"FR-{r['code']}"
    return out
