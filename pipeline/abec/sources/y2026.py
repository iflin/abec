"""2026：議程 xlsx 為骨架（編號、口頭／海報、場次），摘要集 PDF 取全文。

來源（../2026CABE for AI/）：
- 2026 動行口頭議程 網路版.xlsx：OA01…OJ17（各教室工作表）、NP（S101 國家公園署專場）、
  FA（E102 林業及自然保育署專場）。
- 2026動行-海報議程-20251223-版.xlsx：PA01…PJ28。
- 2026 動物行為研討會摘要集.pdf（535 頁）。「-簡化」版是 Quartz 重新輸出，
  拉丁字母大量遺失（如「（ E ）」「導入 影像辨識」），不採用。

摘要集版面：每頁頁首是「OA01 | DAY1」（口頭、海報）或「林業及自然保育署」「國家公園署」
（兩個專場，頁首沒有編號）。跨頁的摘要在續頁重複同一個頁首，因此以頁首把頁面分組，
不會截斷。專場以題目對回議程編號；續頁（例如 NP01 的第 2 頁）以題目對不到議程判定。
每篇：題目（中文，可能再接英文題目）→ 作者（上標數字為單位編號，* # ○ 為報告者／通訊作者）
→ 單位（「1. …」「1 …」，或單獨一行的「1」後接單位）→ email 行 → 摘要 → 關鍵字。

已知原始檔問題：PJ18 那一頁（p.506）是 PJ17 那一頁的完整複本（題目、作者、摘要都是
PJ17 的「流域裡的公民科學—淡水河同步鳥類調查」），PJ18 的真正摘要（陸田奇，西濱快速公路
(台61線)鳥類路殺調查）不在摘要集裡。偵測到與其他編號同內容時，只保留議程的題目與報告者。
"""

from __future__ import annotations

import difflib
import re
import unicodedata

from .. import normalize as N
from . import common as C

YEAR = 2026
ABSTRACT_LEVEL = "digital"
STAR = "corresponding"  # 作者名旁 * 是通訊作者（摘要中「*: email」），報告者另以議程／主總表為準
MATCH_BY_CODE = True

PDF = "2026 動物行為研討會摘要集.pdf"
ORAL_XLSX = "2026 動行口頭議程 網路版.xlsx"
POSTER_XLSX = "2026動行-海報議程-20251223-版.xlsx"

AREA = {
    "A": "動物行為與認知", "B": "族群與群聚生態學", "C": "保育與經營管理", "D": "生理生態學",
    "E": "族群遺傳與分子生態學", "F": "古生物學、系統發育與分類學", "G": "植物生態學與演化",
    "H": "動植物交互關係", "I": "全球變遷與巨觀生態學", "J": "公民科學與生物多樣性資料",
}
SPECIAL = {"NP": ("國家公園署", "國家公園署專場"), "FA": ("林業及自然保育署", "林業及自然保育署專場")}

CJK = N.CJK
PAGEBREAK = "\x0c"
ZW = re.compile("[\u200b-\u200f\u2060\ufeff\u00ad]")
HEADER = re.compile(r"^\s*([OP][A-J]\d{2})\s*\|\s*DAY\s*\d\s*$")
KW = re.compile(r"^\s*[【\[(（]?\s*(關鍵字詞|關鍵字|關鍵詞|key\s*-?\s*words?)\s*[】\])）]?\s*(?:[:：;；]|\s|$)", re.I)
SECTION_HEAD = re.compile(r"^\s*(中文摘要|英文摘要|摘要|abstract)\s*(?:[（(][^)）]{0,20}[)）])?\s*[:：]?\s*$", re.I)
EMAILISH = re.compile(r"@|^\s*[*＊]?\s*\d?\s*[*＊]?\s*[:：；;]\s*\S*$|報告(者|人)|通訊作者|corresponding|e-?mail", re.I)
INST = re.compile(r"會$|機構|(臺|台)灣$|獨立研究|自由業|志工|愛好者|企業社|醫院|工作站|工作室|政府|學程|書院|學苑|國小|國中|館|"
                  r"大學|學院|研究所|學系|系$|中心|博物館|學會|協會|基金會|公司|管理處|分署|署$|研究院|中學|高中|"
                  r"動物園|聯盟|旅行社|試驗所|研究科|科$|"
                  r"Sanctuary|Section|Mine\b|Sdn|Universit|Institut|University|Institute|Department|College|School|"
                  r"Academia|Museum|Center|Centre|Program|Laborator|Zoo|Agency|Ministry|Foundation|Society|"
                  r"Independent|Unit|Division|Bureau|Station|Research|Ltd|Inc\.?$|Co\.|Dept|Univ\.")


# ---------- 議程 ----------

def _cell(v) -> str:
    return "" if v is None else str(v).replace("\n", " ").strip()


def _agenda(cfg) -> dict:
    import openpyxl

    base = C.y2026(cfg)
    out = {}
    wb = openpyxl.load_workbook(base / ORAL_XLSX, read_only=True, data_only=True)
    for ws in wb.worksheets:
        if ws.title == "大會議程":
            continue
        for row in ws.iter_rows(values_only=True):
            row = list(row) + [None] * 6
            if re.fullmatch(r"O[A-J]\d{2}", _cell(row[1])):
                code = _cell(row[1])
                out[code] = {"code": code, "type": "oral", "session": AREA[code[1]],
                             "presenter": _cell(row[3]), "title": _cell(row[5]), "file": ORAL_XLSX}
            elif re.fullmatch(r"(NP|FA)\d{2}", _cell(row[2])):
                code = _cell(row[2])
                out[code] = {"code": code, "type": "oral", "session": SPECIAL[code[:2]][1],
                             "presenter": _cell(row[3]), "title": _cell(row[5]), "file": ORAL_XLSX}
    wb = openpyxl.load_workbook(base / POSTER_XLSX, read_only=True, data_only=True)
    for row in wb.worksheets[0].iter_rows(values_only=True):
        row = list(row) + [None] * 4
        if re.fullmatch(r"P[A-J]\d{2}", _cell(row[0])):
            code = _cell(row[0])
            out[code] = {"code": code, "type": "poster", "session": AREA[code[1]],
                         "presenter": _cell(row[1]), "title": _cell(row[2]), "file": POSTER_XLSX}
    return out


# ---------- 小工具 ----------

def tkey(s) -> str:
    s = N.fold_compat(s or "").translate(N.VARIANTS)
    return re.sub(r"[\W_]+", "", s).lower()


def _sim(a, b) -> float:
    a, b = tkey(a), tkey(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if (a.startswith(b) or b.startswith(a)) and min(len(a), len(b)) >= 8:
        return 0.95
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in s.strip())


def _cjk_ratio(s: str) -> float:
    letters = re.findall(rf"[A-Za-z{CJK}]", s)
    if not letters:
        return 0.0
    return sum(1 for ch in letters if re.match(f"[{CJK}]", ch)) / len(letters)


def _is_pii(s: str) -> bool:
    return bool(C.is_pii_line(s) or EMAILISH.search(s) or C.PHONE.search(s))


ADDRESS = re.compile(r"[路街巷弄]\s*\S{0,6}\d+\s*號|\d+\s*號|\b(?:Rd|Road|Street|St|Sec|Sect|No|Ave|Avenue|Blvd)\b\.?\s*\d"
                     r"|\d+[\w\-]*\s+(?:[A-Z][\w\-.]*\s+){0,4}(?:Rd|Road|Street|St|Ave|Avenue|Blvd)\b", re.I)


def _scrub(s: str) -> str:
    """去掉單位行裡的地址、email、電話片段；剩下的若不像單位就整行丟掉。"""
    if not (_is_pii(s) or ADDRESS.search(s)):
        return s
    segs = re.split(r"[。；;]" if N.has_cjk(s) and not ADDRESS.search(s) else r"[。；;,，]", s)
    keep = [g.strip(" ，,") for g in segs if g.strip(" ，,") and not _is_pii(g) and not ADDRESS.search(g)]
    out = ("，" if N.has_cjk(s) and not re.search(r"[A-Za-z]{3}", s) else ", ").join(keep)
    return out if INST.search(out) else ""


# ---------- 摘要集分組 ----------

def _blocks(cfg, agenda):
    """回傳 [(code 或 None, kind, [ (page, [lines]) ... ])]。kind: coded/special/keynote。"""
    pages = C.pdf_pages(C.y2026(cfg) / PDF)
    blocks = []
    special_titles = {k: [(c, a["title"]) for c, a in agenda.items() if c.startswith(k)] for k in SPECIAL}
    for pno, text in enumerate(pages, start=1):
        lines = text.split("\n")
        nonblank = [l.strip() for l in lines if l.strip()]
        if not nonblank:
            continue
        first = nonblank[0]
        coded = [HEADER.match(l) for l in lines]
        coded = [m.group(1) for m in coded if m]
        if coded:
            code = coded[0]
            body = [l for l in lines if not HEADER.match(l)]
            if blocks and blocks[-1][0] == code:
                blocks[-1][2].append((pno, body))
            else:
                blocks.append((code, "coded", [(pno, body)]))
            continue
        kind = next((k for k, (head, _) in SPECIAL.items() if first == head), None)
        if kind:
            body = lines[lines.index(next(l for l in lines if l.strip() == first)) + 1:]
            head = " ".join(l.strip() for l in body if l.strip())[:120]
            best = max(((_sim(head[:len(t) + 4], t), c) for c, t in special_titles[kind]), default=(0, None))
            if best[0] >= 0.6 or not blocks or blocks[-1][1] != "special":
                blocks.append((best[1] if best[0] >= 0.6 else None, "special", [(pno, body)]))
            else:
                blocks[-1][2].append((pno, body))
            continue
        m = re.match(r"^大會(開幕|閉幕)演講\s*(\d)$", first)
        if m:
            body = lines[lines.index(next(l for l in lines if l.strip() == first)) + 1:]
            if any(l.strip().startswith("【") for l in body[:4]):
                continue  # 講者簡介頁
            blocks.append((None, "keynote", [(pno, body)], f"大會{m.group(1)}演講"))
    return blocks


# ---------- 題目、作者、單位 ----------

_MARKS = r"[\d,，、.\s*＊#※†○]"


def _name_like_cjk(part: str) -> bool:
    q = re.sub(r"[\d,，、.*＊#※†○]+", " ", part).strip()
    if re.fullmatch(rf"[{CJK}]{{2,4}}\s*[A-Z][\w'.\-]*(?:\s+(?:\([^)]*\)|[A-Z][\w'.\-]*)){{0,3}}", q):
        return True  # 「劉彥芹 Anthony Lau」
    p = re.sub(_MARKS + "+", "", part)
    p = re.sub(r"[（(][^）)]*(?:[）)]|$)", "", p)
    return bool(re.fullmatch(rf"[{CJK}·．]{{2,6}}", p)) or bool(re.fullmatch(r"[A-Z][\w'.\-]*(?: [A-Z][\w'.\-]*){0,3}", p.strip()))


def _name_like_en(part: str) -> bool:
    p = re.sub(r"\([^)]*\)|（[^）]*）", "", part)
    p = re.sub(r"[\d*＊#※†○]+", " ", p).strip(" ,")
    p = re.sub(r"\s+", " ", p)
    if not p:
        return True  # 只剩標記（如「*」）
    toks = p.split(" ")
    if not 1 <= len(toks) <= 5:
        return False
    if any(t.lower() in {"of", "the", "in", "on", "for", "to", "by", "with", "from", "under", "a", "an"} for t in toks):
        return False
    return all(re.fullmatch(r"(?:[A-Z][\w'’.\-]*|Jr\.?|de|da|van|von|le|la|bin|binti)", t) for t in toks)


def _is_author_line(s: str) -> bool:
    s = N.fold_compat(s).strip()
    if not s or INST.search(s) and not re.search(rf"[{CJK}]{{2,4}}\s*\d", s):
        return False
    if re.match(r"^\d", s):
        return False
    s = re.sub(r",?\s+and\s+|\s*&\s*", ", ", s)
    parts = [p for p in re.split(r"\s*[、，,；;](?!\s*[\d*＊#])\s*|(?<=[\d*＊.])\s+(?=[^\d\s*,，、.])", s) if p.strip(" ,*")]
    if not parts:
        return False
    if N.has_cjk(s):
        if len(parts) == 1 and re.fullmatch(rf"[{CJK}]{{2,4}}(?:\s+[{CJK}]{{2,4}})+", parts[0].strip()):
            parts = parts[0].split()
        ok = sum(_name_like_cjk(p) for p in parts)
        if ok == len(parts):
            return True
        # 中英混排（梁亦君 1, Wolfgang Goymann2）或姓名後接英文名
        return ok >= 2 and ok >= 0.7 * len(parts)
    ok = sum(_name_like_en(p) for p in parts)
    has_mark = bool(re.search(r"[A-Za-z]\s*[\d*＊]|\d,\s*\*", s))
    if len(parts) == 1:
        return has_mark and ok == 1
    return ok == len(parts) or (has_mark and ok >= 0.7 * len(parts))


_SUPMAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _authors(text: str) -> list[dict]:
    s = N.fold_compat(text).translate(N.VARIANTS).translate(_SUPMAP)
    s = N.clean_space(s, join_cjk=False)
    s = s.replace("＊", "*")
    s = re.sub(r"(?<=\d)\.(?=\s*[\d*])", ",", s)  # 「CHEN1.2.4」「曾苡晴 1.*」
    s = re.sub(r"(?<=\d)\.(?!\d)", "", s)
    # 括號內的逗號不是分隔
    depth, buf, parts = 0, "", []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch in "(（":
            depth += 1
        elif ch in ")）":
            depth = max(0, depth - 1)
        if depth == 0 and ch in "、，,；;":
            rest = s[i + 1:].lstrip()
            if rest[:1] and (rest[0].isdigit() or rest[0] in "*#†"):
                buf += ch  # 上標的一部分（1,2 / 1,*）
            else:
                parts.append(buf)
                buf = ""
        else:
            buf += ch
        i += 1
    parts.append(buf)
    pieces = []
    for p in parts:
        p = re.sub(r"\s+(?:and|&)\s+", "\u0000", p)
        # 漏了逗號：「Liu1,4 HsinYin Miao1,4」「陳一 1 王二 2」
        p = re.sub(r"(?<=[\d*])\s+(?=[A-Z])", "\u0000", p)
        p = re.sub(rf"(?<=[\d*])\s*(?=[{CJK}])", "\u0000", p)
        # 以空白分隔的中文姓名「吳俞萱 孫淑儒 陳永松」
        if re.fullmatch(rf"[{CJK}]{{2,4}}(?: [{CJK}]{{2,4}})+[\d,*#\s]*", p.strip()):
            p = p.strip().replace(" ", "\u0000")
        pieces += p.split("\u0000")
    out = []
    for p in pieces:
        p = p.strip(" ,，、")
        if not p:
            continue
        lead = re.match(r"^[*#○]+\s*", p)
        presenter = bool(lead)
        if lead:
            p = p[lead.end():]
        m = re.search(r"[\s\d,，、*#†○]+$", p)
        marks = m.group(0) if m else ""
        name = p[: m.start()] if m else p
        name = name.strip(" ,*#")
        if not re.search(r"(?:\bJr|\b[A-Z])\.$", name):
            name = name.rstrip(".")
        name = _TITLE_WORDS.sub("", name).strip()
        if not name:
            # 「Chou4, *」被拆成獨立的「*」：併到前一位
            if out and "*" in marks:
                out[-1]["presenter"] = True
            continue
        if re.fullmatch(f"[{CJK}· ]+", name):
            name = name.replace(" ", "")
        presenter = presenter or bool(re.search(r"[*#○]", marks))
        out.append({"name": name, "affil": [int(x) for x in re.findall(r"\d+", marks)], "presenter": presenter})
    # 「LIU, Yu-An1, HSU, Ting-Hsuan2」：大寫姓氏與名字被逗號拆開 → 併回「Yu-An LIU」
    if len(out) >= 2 and len(out) % 2 == 0 and all(
            re.fullmatch(r"[A-Z]{2,}(?:-[A-Z]+)?", out[i]["name"]) and not out[i]["affil"]
            and re.fullmatch(r"[A-Z][a-z]+(?:-[A-Za-z][a-z]+)?", out[i + 1]["name"]) for i in range(0, len(out), 2)):
        out = [{"name": f'{out[i + 1]["name"]} {out[i]["name"]}', "affil": out[i + 1]["affil"],
                "presenter": out[i]["presenter"] or out[i + 1]["presenter"]} for i in range(0, len(out), 2)]
    return out


_AFFIL_END = re.compile(r"(Taiwan|Japan|China|USA|U\.S\.A\.|UK|Australia|Germany|Malaysia|Thailand|Philippines|Korea|"
                        r"France|Canada|Kingdom|Republic|[;；。]|[系所院館會司處署組站])\s*$")


def _affiliations(lines: list[str]) -> list[str]:
    """編號單位 → 依編號排列。處理「1」單獨一行、編號與單位分開成兩欄被拆開的情形。"""
    ls = [N.fold_compat(l).translate(_SUPMAP).strip() for l in lines]
    ls = [re.sub(r"^([a-e])\.\s*", lambda m: f"{ord(m.group(1)) - 96}. ", l) for l in ls]
    ls = [_scrub(l) for l in ls]
    ls = [re.sub(r"\s*\b\d{5,6}\b\s*", " ", l).strip() for l in ls]  # 郵遞區號
    ls = [l for l in ls if l and not re.fullmatch(r"[*＊#]+", l)]
    # 內文式編號：「Academia Sinica…, 2National Taiwan Normal Univ.…, 3National …」
    if ls and not any(re.match(r"^\d{1,2}\s*[.．、]?\s*\D", l) for l in ls) and \
            len(re.findall(rf"(?:[,，、]\s*|\s)\d[A-Z{CJK}]|[,，、]\s*\d\s+[A-Z{CJK}]", " ".join(ls))) >= 2:
        joined = C.join_lines([l for l in ls if not re.fullmatch(r"\d{1,2}", l)])
        ls = re.split(rf"[,，、]\s*(?=\d\s*[A-Z{CJK}])|\s+(?=\d[A-Z{CJK}])", joined)
        ls = [re.sub(r"^(\d)\s*", r"\1. ", l) if re.match(r"\d", l) else "1. " + l for l in ls]
    # 「1」「2」連續數字行，接著同樣數量的單位行（兩欄排版被拆開）
    i, fixed = 0, []
    while i < len(ls):
        if re.fullmatch(r"\d(?:\s*,\s*\d)+", ls[i]) and i + 1 < len(ls) and not re.match(r"\d", ls[i + 1]):
            fixed += [f"{n}. {ls[i + 1]}" for n in re.findall(r"\d", ls[i])]
            i += 2
            continue
        if re.fullmatch(r"\d{1,2}[.*]?", ls[i]):
            j = i
            while j < len(ls) and re.fullmatch(r"\d{1,2}[.*]?", ls[j]):
                j += 1
            nums, k = ls[i:j], j - i
            texts = ls[j:j + k]
            if k > 1 and len(texts) == k and not any(re.match(r"^\d", t) for t in texts):
                fixed += [f"{n.rstrip('*.')}. {t}" for n, t in zip(nums, texts)]
                i = j + k
                continue
            if k == 1 and j < len(ls) and not re.match(r"\d", ls[j]):
                fixed.append(f"{nums[0].rstrip('*.')}. {ls[j]}")
                i = j + 1
                continue
            i = j
            continue
        fixed.append(ls[i])
        i += 1
    items: dict[int, str] = {}
    last = None
    num_re = re.compile(r"^(\d{1,2})\s*\*?\s*[.．、,，:：]?\s*(?=\D)(.+)$")
    numbered = any(num_re.match(l) and not re.match(r"^\d{3,}", l) for l in fixed)
    for l in fixed:
        m = num_re.match(l)
        if m and not re.match(r"^\d{3,}", l):
            if int(m.group(1)) in items:
                continue
            last = int(m.group(1))
            items[last] = m.group(2).strip()
        elif last is not None and (numbered and not (INST.search(l) and _AFFIL_END.search(items[last]))
                                   or re.match(r"^[a-z(]", l) or not INST.search(l) or
                                   items[last].endswith((",", "，", "-", "&", "and", "of"))):
            items[last] += (" " if re.search(r"[A-Za-z,.]$", items[last]) else "") + l  # 續行
        else:
            last = (max(items) + 1) if items else 1
            items[last] = l
    out = []
    for k in sorted(items):
        v = _scrub(C.strip_pii(items[k])).strip(" ,，;；")
        v = re.sub(r"(?<=[A-Za-z])\s+\d{3,6}(?=\s*,)", "", v)  # 郵遞區號「Taipei 115, Taiwan」
        v = re.sub(r"\s+\d$", "", v)
        v = C.clean_text(v)
        if v:
            out.append(v)
    return out


# ---------- 單篇解析 ----------

def _split_header(lines: list[str], agenda_title: str):
    """前置區（題目～email）與摘要本文分開。回傳 (pre_lines, body_lines)。"""
    # 去掉開頭空行
    while lines and not lines[0].strip():
        lines = lines[1:]
    n = len(lines)
    nb = [i for i, l in enumerate(lines) if l.strip()]
    limit = min(n, (nb[29] + 1) if len(nb) >= 30 else n)
    # 1) email／通訊行：最後一個連續的個資行之後
    pii = [i for i in range(limit) if lines[i].strip() and _is_pii(lines[i])]
    if pii:
        end = pii[0]
        while end + 1 < n and (not lines[end + 1].strip() and end + 2 < n and _is_pii(lines[end + 2])
                               or lines[end + 1].strip() and _is_pii(lines[end + 1])):
            end += 1 if lines[end + 1].strip() else 2
        # email 換行的殘段「智涵)」、「#表示共同第一作者」等註記：丟掉
        k = end + 1
        while k < n and (not lines[k].strip() and k + 1 < n) or k < n and (
                re.search(r"(?i)共同第一作者|co-?first|equal(ly)? contribut", lines[k])
                or _width(lines[k]) < 20 and re.fullmatch(r"[^。，,]*[)）]", lines[k].strip())
                or _MARK_LINE.fullmatch(lines[k].strip())):
            k += 1
        while k > end + 1 and not lines[k - 1].strip():
            k -= 1
        return lines[:k], lines[k:]
    # 2) 沒有 email：摘要標題行
    for i in range(limit):
        if SECTION_HEAD.match(lines[i]):
            return lines[:i], lines[i:]
    # 3) 沒有 email：第一個像摘要本文的行（夠長、不是作者或單位）
    for i in range(2, limit):
        s = lines[i].strip()
        if s and _width(s) > 50 and not _affil_like(s) and not _is_author_line(s) and \
                (re.search(r"[。，]", s) or not N.has_cjk(s) and re.search(r"\b(the|of|and|is|are|in|to)\b", s)):
            return lines[:i], lines[i:]
    return lines[:4], lines[4:]


_MARK_LINE = re.compile(r"(?:[a-e\d][\s,，*＊]*)+|[*＊]+")
_AFFIL_START = re.compile(r"^\d{1,2}\s*\*?\s*([.．、:：]|\s|$)|^\d{1,2}[,，]\s*\D|^[a-e]\.\s|^\d[A-Z]")
_TITLE_WORDS = re.compile(r"\s*(特聘教授|副教授|助理教授|教授|署長|副研究員|研究員|博士|主任|處長|局長)$")


def _affil_like(s: str) -> bool:
    return bool(_AFFIL_START.match(s)) or (bool(INST.search(s)) and not _is_author_line(s))


def _has_marks(s: str) -> bool:
    return bool(re.search(r"[\d*＊#○]", s))


def _author_at(ls: list[str], i: int) -> bool:
    """ls[i] 是作者行？沒有上標、只有一個名字的行（可能是題目尾巴），要下一行是單位才算。"""
    s = ls[i]
    if not _is_author_line(s):
        return False
    if _has_marks(s) or len(re.split(r"[、，,；;]|\s+(?=[A-Z])", s.strip(" ,，"))) > 1 and N.has_cjk(s):
        return True
    if not N.has_cjk(s) and "," in s:
        return True
    nxt = ls[i + 1] if i + 1 < len(ls) else ""
    return not nxt or _affil_like(nxt) or _is_pii(nxt) or bool(_MARK_LINE.fullmatch(nxt))


def _title_count(ls: list[str], agenda_title: str) -> int:
    """題目佔幾行：議程題目（可能被截斷）給下限，再往後延伸到作者行之前。"""
    n = min(len(ls), 6)
    k = 0
    if agenda_title:
        scores = [(_sim(C.join_lines(ls[:i]), agenda_title), i) for i in range(1, n + 1)]
        best, i = max(scores, key=lambda x: (round(x[0], 2), -x[1]))
        if best >= 0.6:
            k = i
    if not k:
        k = 1
    zh = _cjk_ratio(" ".join(ls[:k])) > 0.3
    while k < len(ls) - 1 and k < 6:
        s, prev = ls[k], ls[k - 1]
        if _author_at(ls, k) or _affil_like(s) or _is_pii(s):
            break
        broken = prev.count("(") > prev.count(")") or prev.count("（") > prev.count("）") or \
            re.search(r"[A-Za-z\-:,]$", prev) and not N.has_cjk(s) and not zh
        if zh and not N.has_cjk(s) and not broken and not re.search(r"[A-Za-z]$", prev):
            break  # 英文題目，另外處理
        if not zh and N.has_cjk(s):
            break
        k += 1
    return k


_PREFIX = re.compile(r"^(題目|標題|作者|講者|報告者姓名)\s*[:：]\s*")


def _parse_pre(pre: list[str], agenda_title: str):
    ls = [_PREFIX.sub("", l.strip().translate(_SUPMAP)) for l in pre if l.strip() and not SECTION_HEAD.match(l)]
    ls = [re.sub(rf"(?<=[{CJK}]{{2}})\s*(特聘教授|副教授|助理教授|教授|署長|副研究員|研究員)$", "", l) for l in ls]
    ls = [_scrub(l.replace("∗", "*")) for l in ls]
    ls = [l for l in ls if l and not re.search(r"(?i)co-?first|共同第一作者", l)]
    # 上標被拆到獨立行（「1 *」「1」），出現在作者行之前：丟掉
    fa = next((i for i in range(1, len(ls)) if _is_author_line(ls[i]) and not _MARK_LINE.fullmatch(ls[i])), 0)
    mark_lines = [l for i, l in enumerate(ls) if 0 < i < fa and _MARK_LINE.fullmatch(l)]
    ls = [l for i, l in enumerate(ls) if not (0 < i < fa and _MARK_LINE.fullmatch(l))]
    trailing = []
    while len(ls) > 2 and _MARK_LINE.fullmatch(ls[-1]) and re.search(r"[*＊,]|^[a-e]$", ls[-1]):
        m = ls.pop()
        if not re.fullmatch(r"[*＊\s]+", m):
            trailing.insert(0, m)
    mark_lines += trailing
    if not ls:
        return None, None, [], [], []
    k = _title_count(ls, agenda_title)
    title_lines = ls[:k]
    # 另一種語言的題目（中文題目後接英文題目，或反之）
    zh_title = _cjk_ratio(" ".join(title_lines)) > 0.3
    other = []
    while k < len(ls) - 1 and not _author_at(ls, k) and not _affil_like(ls[k]) \
            and N.has_cjk(ls[k]) != zh_title:
        other.append(ls[k])
        k += 1
    rest = ls[k:]
    j = 0
    ambiguous = False
    while j < len(rest):
        s = rest[j]
        prev = rest[j - 1] if j else ""
        if j > 0 and re.fullmatch(r"[\d,*#\s]+", s):
            e = j
            while e < len(rest) and re.fullmatch(r"[\d,*#\s]+", rest[e]):
                e += 1
            if e < len(rest) and re.match(r"[，、,]", rest[e]):
                # 「張睿恒 / 2 / ，段文宏 1」：上標被擠到下一行
                ambiguous = ambiguous or e - j > 1
                j = e
                continue
        if j > 0 and re.match(r"[，、,]\s*\S", s) and _is_author_line(s.lstrip("，、, ")):
            j += 1
            continue
        if j > 0 and (_AFFIL_START.match(s) or INST.search(s) and not _is_author_line(s)):
            break
        cont = j > 0 and (re.search(r"[,，、&]\s*$|\band$", prev) or prev.count("（") > prev.count("）")
                          or prev.count("(") > prev.count(")")
                          or (re.fullmatch(r"[A-Za-z\-'’ ]{1,25}\d[\d,.*\s]*", s) is not None))
        if cont or (j == 0 and not _affil_like(s)) or _is_author_line(s):
            j += 1
            continue
        break
    author_lines, affil_lines = rest[:j], rest[j:]
    if zh_title:
        title, title_en = C.join_lines(title_lines), (C.join_lines(other) or None)
    else:
        title, title_en = (C.join_lines(other), C.join_lines(title_lines)) if other else (C.join_lines(title_lines), None)
    authors = _authors(C.join_lines(author_lines)) if author_lines else []
    if ambiguous:  # 上標與姓名的對應無法確定
        for a in authors:
            a["affil"] = []
    # 上標整排被拆到作者行之前（每位作者一行）：依序配回
    if mark_lines and len(mark_lines) == len(authors) and not any(a["affil"] for a in authors):
        for a, m in zip(authors, mark_lines):
            a["affil"] = [int(x) if x.isdigit() else ord(x) - 96 for x in re.findall(r"\d+|[a-e]", m)]
            a["presenter"] = a["presenter"] or bool(re.search(r"[*＊]", m))
    affils = _affiliations(affil_lines)
    return title, title_en, authors, affils, author_lines


_LIST = re.compile(r"^(\d{1,2}\s*[.、)）]\s*\D|[(（]\d{1,2}[)）]|[一二三四五六七八九十]{1,2}\s*、)")


def _parse_body(body: list[str]):
    """摘要本文：接回硬換行、分段、抽出關鍵字。回傳 (abstract, abstract_en, kw, kw_en)。"""
    # 去掉頁尾的頁碼（單獨數字行）與空行
    ls = [l if l == PAGEBREAK else l.rstrip() for l in body]
    widths = sorted(_width(l) for l in ls if l.strip())
    full = widths[len(widths) // 2] if len(widths) >= 5 else 0  # 中位數 ≈ 滿行寬
    segs, cur, kws = [], [], []
    i = 0
    while i < len(ls):
        if ls[i] == PAGEBREAK:  # 換頁：段落照常接續
            i += 1
            continue
        s = ls[i].strip()
        if KW.match(s):
            kw = s
            i += 1
            if not KW.sub("", s).strip(" :：;；"):  # 「關鍵字」單獨一行，內容在下一行
                while i < len(ls) and not ls[i].strip():
                    i += 1
                if i < len(ls):
                    kw += " " + ls[i].strip()
                    i += 1
            # 關鍵字續行：直到空行、下一個標題或下一段
            while i < len(ls) and ls[i].strip() and not KW.match(ls[i]) and not SECTION_HEAD.match(ls[i]) \
                    and not re.match(r"(?i)\s*(致謝|誌謝|acknowledg)", ls[i]) \
                    and (re.search(r"[,，、;；]\s*$", kw) or not re.search(r"[。]$", ls[i].strip())
                         and (_width(kw.split("\n")[-1]) > 0.7 * full or _width(ls[i]) <= 20
                              and not re.search(r"[。.]$", kw))):
                kw += "\n" + ls[i].strip()
                i += 1
            kw = re.sub(r"(?<=[A-Za-z])-\n(?=[a-z])", "", kw)
            kw = re.sub(rf"(?<=[{CJK}、，])\n(?=[{CJK}])", "", kw)
            kws.append(kw.replace("\n", " "))
            if cur:
                segs.append(cur)
                cur = []
            continue
        if kws and re.match(r"(?i)(致謝|誌謝|acknowledg)", s):  # 關鍵字之後的致謝：不屬摘要
            while i < len(ls) and ls[i].strip() and ls[i] != PAGEBREAK:
                i += 1
            continue
        if SECTION_HEAD.match(s):
            if cur:
                segs.append(cur)
                cur = []
            i += 1
            continue
        if re.fullmatch(r"\d{1,3}", s) or (not cur and s and _MARK_LINE.fullmatch(s)) or re.fullmatch(r"[*＊#./，,、。；;\s]+", s or "x"):
            i += 1
            continue
        if C.EMAIL.search(s) or re.match(r"(?i)^[*＊]?\s*(通訊作者|corresponding author|e-?mail\s*[:：])", s):
            i += 1
            continue
        # 條列項目「1. …」「(1) …」「一、…」前分段
        if cur and cur[-1] != "" and _LIST.match(s):
            cur.append("")
        if not s:
            # 空行：只有在上一行是句末時才當段落分隔（pdftotext 會在錯位的標點旁插入空行）
            if cur and cur[-1] and re.search(r"[。.!?！？」）):：]$", cur[-1].strip()):
                cur.append("")
            i += 1
            continue
        cur.append(ls[i])
        # 短行（段落最後一行或小標題）→ 段落結束
        nxt = next((x.strip() for x in ls[i + 1:] if x.strip() and x != PAGEBREAK), "")
        if re.fullmatch(r"[，,、。；;]+", nxt):
            pass  # 標點被擠到下一行：不是段落結尾
        elif s and full and _width(s) < 0.8 * full and (re.search(r"[。.!?！？」）):：]$", s) or _LIST.match(s)):
            cur.append("")
        i += 1
    if cur:
        segs.append(cur)
    texts = [C.clean_abstract(C.join_lines(seg)) for seg in segs]
    texts = [t for t in texts if t]
    zh = [t for t in texts if _cjk_ratio(t) > 0.3]
    en = [t for t in texts if _cjk_ratio(t) <= 0.3]
    if zh:
        abstract = "\n".join(zh)
        abstract_en = "\n".join(en) or None
    else:
        abstract, abstract_en = ("\n".join(en) or None), None
    kw, kw_en = [], []
    for k in kws:
        # 括號內的逗號不是關鍵字分隔（common.split_keywords 會切開）
        k = re.sub(r"[（(][^（()）]*[)）]", lambda m: re.sub(r"[,，、]\s*", "\u2e34", m.group(0)), k)
        lst = [x.replace("\u2e34", ", ") for x in C.split_keywords(k)]
        if len(lst) == 1 and lst[0].count("脫") >= 2:  # 字型對應錯誤：分隔符號變成「脫」
            lst = [x for x in lst[0].split("脫") if x]
        if _cjk_ratio(k.split("：", 1)[-1].split(":", 1)[-1]) > 0.3 or re.match("關鍵", k.strip()):
            kw += lst
        else:
            kw_en += lst
    if not kw and kw_en and not zh:
        kw, kw_en = kw_en, []
    return abstract, abstract_en, kw, kw_en


def _garbled(text: str | None) -> bool:
    """文字層字型對應損壞（「成河河烏族群動動的要因因」「（」取代他字）：寧可不收摘要。"""
    if not text:
        return False
    dbl = len(re.findall(rf"([{CJK}])\1", text))
    imb = abs(text.count("（") - text.count("）")) + abs(text.count("(") - text.count(")"))
    odd = len(re.findall(r"[、，。][、，。]|^[、，。]", text, re.M))
    return dbl >= 2 and (dbl * 2 + imb * 2 + odd * 3) / len(text) * 1000 >= 20


def _parse_block(pages, agenda_title):
    lines = []
    for k, (pno, body) in enumerate(pages):
        b = [ZW.sub("", l) for l in body]
        while b and not b[-1].strip():
            b.pop()
        while b and re.fullmatch(r"\s*\d{1,3}\s*", b[-1]):
            b.pop()
            while b and not b[-1].strip():
                b.pop()
        if k > 0:
            while b and not b[0].strip():
                b.pop(0)
            lines.append(PAGEBREAK)
        lines += b
    pre, body = _split_header(lines, agenda_title)
    title, title_en, authors, affils, author_lines = _parse_pre(pre, agenda_title)
    # 中文摘要＋關鍵字之後，接著另一種語言的完整版本（題目、作者、email、摘要）
    authors_en = []
    kw_i = next((i for i, l in enumerate(body) if KW.match(l)), None)
    if kw_i is not None:
        h2 = kw_i + 1
        while h2 < len(body) and body[h2].strip() and body[h2] != PAGEBREAK:
            h2 += 1
        while h2 < len(body) and not body[h2].strip():
            h2 += 1
        j = next((x for x in range(h2, min(len(body), h2 + 25)) if C.EMAIL.search(body[x])), None)
        if j is not None and h2 < j:
            t2, t2e, a2, _, _ = _parse_pre(body[h2:j + 1], "")
            if t2 and N.has_cjk(t2) != N.has_cjk(title or ""):
                if not title_en and not N.has_cjk(t2):
                    title_en = t2
                elif not N.has_cjk(title or "") and N.has_cjk(t2):
                    title, title_en = t2, title
                authors_en = a2 if not any(N.has_cjk(a["name"]) for a in a2) else []
                body = body[:h2] + body[j + 1:]
    abstract, abstract_en, kw, kw_en = _parse_body(body)
    damaged = _garbled(abstract)
    if damaged:
        abstract = None  # 原稿本身印壞（看原稿頁面也是錯字），兩個版本的摘要集都一樣
    return {"title": title, "title_en": title_en, "authors": authors, "authors_en": authors_en, "affiliations": affils,
            "abstract": abstract, "abstract_en": abstract_en, "keywords": kw, "keywords_en": kw_en,
            "damaged": damaged, "_body_key": tkey(" ".join(body))[:400]}


def extract(cfg) -> list[dict]:
    agenda = _agenda(cfg)
    blocks = _blocks(cfg, agenda)
    parsed = {}
    keynotes = []
    for blk in blocks:
        code, kind, pages = blk[0], blk[1], blk[2]
        at = agenda.get(code, {}).get("title", "") if code else ""
        p = _parse_block(pages, at)
        p["page"] = pages[0][0]
        if kind == "keynote":
            p["session"] = blk[3]
            keynotes.append(p)
            continue
        if code is None:
            continue
        if code in parsed:  # 同一編號出現兩次：保留內容較長者
            if len(p["abstract"] or "") <= len(parsed[code]["abstract"] or ""):
                continue
        parsed[code] = p
    # 與其他編號內容相同（原始檔重複頁，如 PJ18 = PJ17）
    seen = {}
    for code in sorted(parsed, key=lambda c: parsed[c]["page"]):
        k = parsed[code]["_body_key"]
        if k and k in seen:
            parsed[code] = {"duplicate_of": seen[k], "page": parsed[code]["page"]}
        else:
            seen[k] = code
    out = []
    for code, ag in agenda.items():
        p = parsed.get(code)
        base = dict(code=code, type=ag["type"], session=ag["session"])
        if not p or p.get("duplicate_of"):
            # 摘要集缺漏或重複頁：只用議程
            out.append(C.record(**base, title=C.clean_title(ag["title"]),
                                authors=[{"name": ag["presenter"], "affil": [], "presenter": True}] if ag["presenter"] else [],
                                file=ag["file"], page=None, flags=["abstract_missing_in_source"]))
            continue
        title, title_en = p["title"], p["title_en"]
        # 題目與議程差太多時（解析失誤），以議程題目為準
        if max(_sim(title, ag["title"]), _sim(title_en, ag["title"]), _sim(f"{title}{title_en or ''}", ag["title"])) < 0.5:
            title, title_en = ag["title"], None
        authors = p["authors"] or ([{"name": ag["presenter"], "affil": [], "presenter": True}] if ag["presenter"] else [])
        na = len(p["affiliations"])
        for a in authors:
            if na and any(i > na for i in a["affil"]):
                fixed = []
                for i in a["affil"]:
                    ds = [int(d) for d in str(i)]
                    fixed += ds if i > na and len(ds) > 1 and all(1 <= d <= na for d in ds) else [i]
                a["affil"] = fixed
        authors_en = p.get("authors_en") or []
        zh_a = [a for a in authors if N.has_cjk(a["name"]) and not re.search("[A-Za-z]", a["name"])]
        en_a = [a for a in authors if not N.has_cjk(a["name"])]
        if not authors_en and zh_a and len(zh_a) == len(en_a) and len(zh_a) + len(en_a) == len(authors):
            authors, authors_en = zh_a, en_a
        if authors and len(p["affiliations"]) == 1 and not any(a["affil"] for a in authors):
            for a in authors:
                a["affil"] = [1]
        out.append(C.record(
            **base,
            title=C.clean_title(title) if title else None,
            title_en=C.clean_title(title_en) if title_en else None,
            authors=authors, authors_en=authors_en, affiliations=p["affiliations"],
            abstract=p["abstract"], abstract_en=p["abstract_en"],
            keywords=p["keywords"], keywords_en=p["keywords_en"],
            file=PDF, page=p["page"], flags=["abstract_damaged_in_source"] if p["damaged"] else []))
    order = {c: i for i, c in enumerate(agenda)}
    out.sort(key=lambda r: (0 if r["type"] == "oral" else 1, r["code"][:2] if r["code"][:2] in SPECIAL else "~",
                            order.get(r["code"], 0)))
    for p in keynotes:
        if len(p["authors"]) == 1:
            p["authors"][0]["presenter"] = True  # 演講者本人
        out.append(C.record(type="keynote", session=p["session"], title=C.clean_title(p["title"]),
                            authors=p["authors"], affiliations=p["affiliations"], abstract=p["abstract"],
                            abstract_en=p["abstract_en"], keywords=p["keywords"], keywords_en=p["keywords_en"],
                            file=PDF, page=p["page"]))
    return out
