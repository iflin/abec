"""2024（第 35 屆，中研院生物多樣性研究中心，2024-01-22～24）：大會手冊 PDF 的摘要集為主，
同一本手冊前段的議程表提供時段、場地與報告者。

來源（網路資料/2024/）：
- `2024CABE動行大會手冊_20240119.pdf`（480 頁）。p.22 大會專題演講議程（場地 A）、p.23–28
  各場地平行場次議程表（場地 B–G）、p.29–38 海報講者／題目／序號一覽、p.50 投稿序號編碼說明、
  p.52–471 摘要集（大會專題演講 → 主題演講 → 林保署專題成果報告 → 口頭報告 → 海報），
  每篇恰好一頁，頁首第二行是編號。
- 其餘四個檔（不含摘要版手冊、平行場次議程總表、各場地議程表、議程簡表）內容與手冊前段相同；
  單獨的「各場地議程表(A-G).pdf」中文字型沒有文字層（pdftotext 只取得英文），因此一律用手冊。

編號規則（手冊 p.50）：
- 口頭 `B02I`：第一碼 A–G 為場地，第二三碼為該場地流水號，第四碼為主題分類 A–L；
  第四碼 S 是主題演講講者（Invited Talks）與林保署場次（場地 G）講者。場地 A 是大會專題演講。
- 海報 `PA001`：第二碼為主題分類 A–L，後三碼為流水號 001–275。

摘要頁版面（pdfplumber 取字元與字級；pdftotext 會把上標拆成獨立行、英文單位行黏成一串）：
    頁首（12pt）、編號（12pt）
    題目（17.2pt；有雙語題目時第二語言 14pt，偶有 20pt + 14pt）
    作者（12pt，偶有 11 / 10pt；上標 8pt 為單位編號）
    單位（10pt，偶有 9 / 8pt；行首上標 7pt 為編號；沒有編號的行是上一單位的續行）
        最後一個編號常是「通訊作者 email」或「Corresponding Author …」：
        指向它的作者記為 corresponding，該項不列入單位
    摘要內文（12pt，首行縮排為段落起點）
    Keywords— …（12pt）
    頁碼（10pt；少數頁的 Keywords 排在頁碼之後）
英文內文是排版軟體自動斷字（行尾「ther-」＋「moregulatory」），以系統字典判斷行尾連字號
要不要保留；行中的連字號（「individ-ual」）是投稿原文，不動。

作者旁沒有 * 標記；報告者取自議程（口頭「講者」欄、海報「姓名」欄），以姓名對回作者清單，
故 STAR = "presenter"。另外輸出的鍵：`corresponding`（作者，見上）、`presenter_name`（議程上的
報告者原文）、`month`、`day`、`time`（「13:30-13:55」，海報無）、`room`（場地名稱）。
學生競賽：手冊說明有口頭與海報競賽，但議程與摘要都沒有逐篇標示參賽者，因此不輸出 competition。

type：場地 A（大會專題演講）與第四碼 S 的主題演講為 keynote（比照 2016、2017 場次邀請講者），
場地 G 林保署專題成果報告為 oral，其餘口頭為 oral、P 開頭為 poster。
session：主題分類中文名；主題演講用同場次後續報告的分類；場地 G 為「農業部林業及自然保育署專題成果報告」；
場地 A 為「大會專題演講」。
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from pathlib import Path

from . import common as C
from .. import normalize as N

YEAR = 2024
ABSTRACT_LEVEL = "digital"
STAR = "presenter"  # 作者旁沒有 * 標記；presenter 由議程報告者對回作者清單
MATCH_BY_CODE = True

PDF = "2024CABE動行大會手冊_20240119.pdf"

TOPIC = {
    "A": "族群與群聚生態學", "B": "野生動植物保護與經營管理", "C": "動物行為與演化", "D": "生理生態學",
    "E": "植物生態學與動植物交互關係", "F": "系統分類、族群遺傳與演化", "G": "古生物學",
    "H": "分子生態與親緣地理學", "I": "全球變遷與巨觀生態學", "J": "公民科學與生態監測",
    "K": "生物多樣性資料應用", "L": "其他",
}
TOPIC_EN = {
    "A": "Population & Community Ecology", "B": "Wildlife Conservation & Management", "C": "Animal Behavior",
    "D": "Physiological Ecology", "E": "Plant Ecology & Plant-Animal Interaction",
    "F": "Systematics, Population Genetics & Evolution", "G": "Palaeontology",
    "H": "Molecular Ecology & Phylogeography", "I": "Global Change & Macroecology",
    "J": "Citizen Science & Ecological Monitoring", "K": "Biodiversity Data Use", "L": "Others",
}
# 場地（手冊 p.4 大會議程簡表）
ROOM = {
    "A": "學術活動中心 1F 大禮堂", "B": "跨領域大樓 1F 演講廳", "C": "跨領域大樓 1F C101 會議室",
    "D": "生醫所 B1 B1B 演講廳", "E": "生醫所 B1 B1C 演講廳", "F": "基因體中心 1F 演講廳",
    "G": "生化所 1F 103 階梯教室",
}
POSTER_ROOM = "人文社會科學館 3F & 4F"
SESSION_A = "大會專題演講"
SESSION_G = "農業部林業及自然保育署專題成果報告"

ORAL_CODE = re.compile(r"^[A-G]\d{2}[A-LS]$")
POSTER_CODE = re.compile(r"^P[A-L]\d{3}$")
TIME = re.compile(r"^\d{1,2}:\d{2}$")
KW = re.compile(r"^\s*(Keywords?|關鍵字|關鍵詞)\s*[—–\-:：]*\s*", re.I)
CORR = re.compile(r"通訊作者|corresponding\s*author", re.I)
_CUT = re.compile(r"(?i)[。.,，;；:：]?\s*(通訊作者|聯絡作者|corresponding|e-?mail|電話|tel[:：.]|fax|傳真|地址|address)\b.*$")
_EN_ADDR = re.compile(r"(?i)\b(no\.\s*\d|road|rd\.?|st\.|street|sec\.|section|lane|ln\.|alley|dist\.)(?=\s|$)")


def _path(cfg) -> Path:
    return C.raw_web(cfg) / "2024" / PDF


# ---------- 字元 → 行 ----------

def _main_size(chars) -> float:
    sizes = [c["size"] for c in chars if c["text"].strip()]
    return round(max(sizes), 1) if sizes else 0.0


def _ox(c) -> float:
    """字元的排版原點 x。假斜體（以傾斜矩陣畫的正體字）的 x0／x1 是傾斜後的外框，會互相重疊，
    所以字距一律用原點加字寬（adv）計算。"""
    m = c.get("matrix")
    return m[4] if m else c["x0"]


def _line_text(chars, sup_marks=False) -> str:
    """依 x 排序重組一行文字。原始檔大多沒有空白字元：字距大於字級 12% 視為空白（詞內字距幾乎都 ≤ 10%）。
    sup_marks：上標（字級小於行內主字級 80%）以「^{…}」包起來（作者、單位行用）。"""
    chars = sorted(chars, key=_ox)
    main = max((c["size"] for c in chars if c["text"].strip()), default=0)
    out, prev, in_sup = [], None, False
    for c in chars:
        t = c["text"]
        if not t.strip():
            if out and out[-1] != " ":
                out.append(" ")
            prev = c
            continue
        sup = sup_marks and c["size"] < main * 0.8
        if prev is not None and _ox(c) - _ox(prev) - prev.get("adv", prev["x1"] - prev["x0"]) \
                > min(c["size"], prev["size"]) * 0.12 and out and out[-1] != " ":
            if in_sup and sup:
                pass  # 上標內的間距（「1, 2」）不加空白
            else:
                out.append(" ")
        if sup and not in_sup:
            out.append("^{")
            in_sup = True
        elif not sup and in_sup:
            out.append("}")
            in_sup = False
        out.append(t)
        prev = c
    if in_sup:
        out.append("}")
    return re.sub(r" +", " ", "".join(out)).strip()


def _page_lines(page) -> list[dict]:
    """pdfplumber 的行；把只有幾個上標／下標字元的碎行（「CO₂」的 2、「Na⁺」的 +）併回最近的行。"""
    raw = [{"top": l["top"], "bottom": l["bottom"], "x0": l["x0"], "chars": list(l["chars"])}
           for l in page.extract_text_lines(return_chars=True, x_tolerance=1.5)]
    main, frags = [], []
    for l in raw:
        txt = "".join(c["text"] for c in l["chars"]).strip()
        if len(txt) <= 3 and re.fullmatch(r"[\d+\-−–,]+", txt) and not (l["top"] > 770):
            frags.append(l)
        else:
            main.append(l)
    for f in frags:
        if not main:
            main.append(f)
            continue
        best = min(main, key=lambda l: abs((l["top"] + l["bottom"]) / 2 - (f["top"] + f["bottom"]) / 2))
        best["chars"].extend(f["chars"])  # 併入垂直距離最近的行，字元依 x 排回原位
    for l in main:
        l["size"] = _main_size(l["chars"])
        l["x0"] = min(c["x0"] for c in l["chars"])
    main.sort(key=lambda l: l["top"])
    return main


# ---------- 英文斷字 ----------

@lru_cache(maxsize=1)
def _words() -> frozenset:
    p = Path("/usr/share/dict/words")
    if not p.exists():
        return frozenset()
    return frozenset(w.strip().lower() for w in p.read_text(errors="ignore").split())


def _is_word(w: str) -> bool:
    ws = _words()
    w = w.lower()
    if w in ws:
        return True
    for suf, rep in (("ies", "y"), ("es", ""), ("s", ""), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"),
                     ("ly", ""), ("al", ""), ("er", ""), ("d", "")):
        if w.endswith(suf) and w[: -len(suf)] + rep in ws:
            return True
    return False


def _dehyphen(prev: str, nxt: str) -> bool:
    """行尾「xxx-」接下一行：True 表示是自動斷字（去掉連字號直接相連）。"""
    if not _words():
        return False
    a = re.search(r"([A-Za-z]+)-$", prev)
    b = re.match(r"([A-Za-z]+)", nxt)
    if not a or not b:
        return False
    left, right = a.group(1), b.group(1)
    if left[0].isupper() and right[0].isupper():
        return False  # 「Ying-Yung」「Non-Reefal」
    if _is_word(left + right):
        return True
    if _is_word(left) and _is_word(right):
        return False  # long-term、anti-predatory、small-sized
    return right[0].islower()


def _join(lines: list[str]) -> str:
    out = []
    for s in lines:
        s = s.strip()
        if out and s and re.search(r"[A-Za-z]-$", out[-1]):
            out[-1] = (out[-1][:-1] if _dehyphen(out[-1], s) else out[-1]) + s
        else:
            out.append(s)
    return C.join_lines(out)


# ---------- 作者 ----------

_SEP = re.compile(r"\s*(?:[,，、;；]|\band\b|&)\s*")
_PAREN = re.compile(r"^(.*?)\s*[(（]\s*([^()（）]+?)\s*[)）]$")


def _authors(text: str):
    """「Chung-Te Chang^{1,2,5} , Li-Chin Lee^{3}」→ 作者清單（affil 為上標編號）。
    「Hao-Sen Chen (陳濠森)^{1,3}」雙語姓名拆成 authors 與 authors_en。"""
    text = N.fold_compat(text).translate(N.VARIANTS)
    out, pos = [], 0
    for m in re.finditer(r"\^\{([^}]*)\}", text):
        before = text[pos:m.start()]
        parts = [p for p in _SEP.split(before) if p.strip()]
        for p in parts[:-1]:
            out.append([p.strip(), ""])
        if parts:
            out.append([parts[-1].strip(), m.group(1)])
        elif out:
            out[-1][1] += "," + m.group(1)
        pos = m.end()
    for p in _SEP.split(text[pos:]):
        if p.strip():
            out.append([p.strip(), ""])
    zh, en = [], []
    for name, marks in out:
        name = name.strip(" *＊#")
        if not name:
            continue
        tail = re.search(r"(?<=[A-Za-z])\s*(\d{1,2}(?:,\d{1,2})*)$", name)
        if tail and not marks:
            # 上標沒有縮小字級（「Yu-Ting Zhang1」）
            name, marks = name[:tail.start()].strip(), tail.group(1)
        a = {"name": name, "affil": [int(x) for x in re.findall(r"\d+", marks)],
             "presenter": False}
        if re.search(r"[*＊#]", marks):
            a["marked"] = True
        pm = _PAREN.match(name)
        if pm and N.has_cjk(pm.group(1)) != N.has_cjk(pm.group(2)):
            # 「Hao-Sen Chen (陳濠森)」或「吳士緯 (Shipher Wu)」
            cn, ln = (pm.group(2), pm.group(1)) if N.has_cjk(pm.group(2)) else (pm.group(1), pm.group(2))
            zh.append({**a, "name": cn.replace(" ", "")})
            en.append({**a, "name": re.sub(r"\s+", " ", ln)})
            continue
        if re.fullmatch(f"[{C.CJK} ]+", name):
            a["name"] = name.replace(" ", "")
        zh.append(a)
    if en and len(en) != len(zh):
        en = []
    # 「Chun-Kai, Yang^{1}」：英文名被逗號切成「名」「姓」兩位作者
    if any(a["affil"] for a in zh) and not en:
        merged = []
        for a in zh:
            p = merged[-1] if merged else None
            if p and not p["affil"] and a["affil"] and not N.has_cjk(p["name"] + a["name"]) \
                    and " " not in p["name"]:
                merged[-1] = {**a, "name": f"{p['name']} {a['name']}"}
                continue
            merged.append(a)
        zh = merged
    return zh, en


# ---------- 單位 ----------

def _clean_affil(v: str) -> str:
    v = C.strip_pii(v)
    m = _CUT.search(v)
    if m:
        v = v[:m.start()]
    if not N.has_cjk(v):
        parts = [x.strip() for x in v.split(",")]
        parts = [x for x in parts if x and not _EN_ADDR.search(x) and not re.fullmatch(r"[\d\-\s]+", x)]
        v = ", ".join(parts)
    v = re.sub(r"\s+\d{3,6}(?:-\d{3,4})?(?=\s*[,，]|\s*$)", "", v)
    v = re.sub(r"(?<=[,，])\s*\d{3,6}\s+(?=[A-Z])", " ", v)
    return v.strip(" ,，。.;；:：")


def _affiliations(lines: list[str]):
    """「^{1}單位」→ 依編號；回傳 (單位清單, 通訊作者編號, 報告者編號, 編號對照)。"""
    groups: list[list] = []
    for s in lines:
        m = re.match(r"^\^\{([^}]*)\}\s*(.*)$", s)
        if m:
            nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
            groups.append([nums, [m.group(2)]])
        elif groups:
            groups[-1][1].append(s)
        else:
            groups.append([[], [s]])
    corr, pres, email_only, items = set(), set(), set(), {}
    for nums, text in groups:
        txt = re.sub(r"\^\{([^}]*)\}", r"\1", _join(text).replace("\n", " "))
        if CORR.search(txt) and not re.sub(CORR, "", _CUT.sub("", txt)).strip(" ,，:："):
            corr.update(nums)
            continue
        if re.match(r"^\s*(報告者|報告人|presenter|presenting author)\s*[:：]?\s*$", re.sub(f"(?<=[{C.CJK}])\\s+(?=[{C.CJK}])", "", C.strip_pii(txt)), re.I):
            pres.update(nums)  # 「^{3}報告者」：上標指向報告者
            continue
        if C.EMAIL.search(txt) and not C.strip_pii(txt).strip(" ,，:：;；"):
            email_only.update(nums)  # 只有 email 的編號（C22D「6 leelichuen92@…」）
            continue
        if CORR.match(txt.strip()) or re.match(r"(?i)^\s*(通訊作者|corresponding)", txt):
            corr.update(nums)
            continue
        v = _clean_affil(txt)
        if not v:
            continue
        k = nums[0] if nums else (max(items) + 1 if items else 1)
        while k in items:
            k += 1
        items[k] = v
    if not corr:
        corr = email_only  # 沒有「通訊作者」項時，只有 email 的編號視為通訊作者；有時（PC100）是學生的聯絡信箱，不算
    keys = sorted(items)
    remap = {k: i + 1 for i, k in enumerate(keys)}
    return [C.clean_text(items[k]) for k in keys], corr, pres, remap


# ---------- 題目 ----------

def _titles(lines: list[dict]):
    """題目行（字級 ≥ 13.5）。字級分兩組時，各為一種語言；否則依中英文切分。"""
    if not lines:
        return None, None
    sizes = sorted({l["size"] for l in lines}, reverse=True)
    if len(sizes) > 1:
        first = [l["text"] for l in lines if l["size"] == sizes[0]]
        second = [l["text"] for l in lines if l["size"] != sizes[0]]
        groups = [first, second]
    else:
        txt = [l["text"] for l in lines]
        k = next((i for i, t in enumerate(txt) if i and N.has_cjk(t) != N.has_cjk(txt[0])
                  and not N.has_cjk(txt[i - 1][-3:]) == N.has_cjk(t[:3])), None)
        # 只在語言整行切換、且前一行是完整句尾時切開；否則整段同一題目
        groups = [txt[:k], txt[k:]] if k and _lang(txt[:k]) != _lang(txt[k:]) else [txt]
    zh = en = None
    for g in groups:
        t = _join(g).replace("\n", " ")
        if _lang(g) == "zh" and zh is None:
            zh = t
        elif en is None:
            en = t
        else:
            zh = (zh or "") + " " + t
    if not zh:
        zh, en = en, None
    return C.clean_title(zh) if zh else None, C.clean_text(en, tai=False) if en else None


def _lang(lines) -> str:
    s = "".join(lines)
    cjk = len(re.findall(f"[{C.CJK}]", s))
    lat = len(re.findall(r"[A-Za-z]", s))
    return "zh" if cjk * 2 >= lat * 0.5 and cjk >= 3 else "en"


# ---------- 摘要頁 ----------

def _parse_page(page, pno: int) -> dict | None:
    lines = _page_lines(page)
    body_lines = [l for l in lines if l["top"] > 50]
    if not body_lines:
        return None
    code = _line_text(body_lines[0]["chars"])
    if not (ORAL_CODE.match(code) or POSTER_CODE.match(code)):
        return None
    rest = body_lines[1:]
    # 頁碼（可能不是最後一行）
    rest = [l for l in rest if not (l["top"] > 775 and _line_text(l["chars"]) == str(pno))]
    i = 0
    title_l = []
    while i < len(rest) and rest[i]["size"] >= 13.5:
        title_l.append({"size": rest[i]["size"], "text": _line_text(rest[i]["chars"])})
        i += 1
    au_size = rest[i]["size"] if i < len(rest) else 0
    au_l = []
    while i < len(rest) and rest[i]["size"] == au_size:
        au_l.append(_line_text(rest[i]["chars"], sup_marks=True))
        i += 1
    af_l = []
    while i < len(rest) and rest[i]["size"] < au_size and rest[i]["size"] < 11.5:
        af_l.append(_line_text(rest[i]["chars"], sup_marks=True))
        i += 1
    body = rest[i:]
    flags = []
    title, title_en = _titles(title_l)
    authors, authors_en = _authors(re.sub(r"(?<=[A-Za-z]-) (?=[A-Za-z])", "", " ".join(au_l))) if au_l else ([], [])
    affiliations, corr, pres, remap = _affiliations(af_l)
    for lst in (authors, authors_en):
        for a in lst:
            if any(k in corr for k in a["affil"]):
                a["corresponding"] = True
            if any(k in pres for k in a["affil"]):
                a["presenter"] = True
            a["affil"] = [remap[k] for k in a["affil"] if k in remap]
            a.pop("marked", None)
    # 內文與關鍵字
    paras, kw = [], None
    left = min((l["x0"] for l in body), default=72)
    for l in body:
        t = _line_text(l["chars"])
        if not t:
            continue
        if kw is None and KW.match(t):
            kw = [KW.sub("", t)]
            continue
        if kw is not None:
            kw.append(t)
            continue
        if paras and l["x0"] > left + 12:
            paras.append("")
        paras.append(t)
    while paras and C.is_pii_line(paras[-1]):
        paras.pop()
    abstract = C.clean_abstract(_join(paras)) if paras else None
    abstract_en = None
    if abstract:
        # 中英文摘要並列（D06S）：長段落分屬兩種語言時拆開
        ps = abstract.split("\n")
        langs = [_lang([q]) if len(q) > 80 else None for q in ps]
        if "zh" in langs and "en" in langs:
            zh_p = [q for q, l in zip(ps, langs) if l != "en"]
            en_p = [q for q, l in zip(ps, langs) if l == "en"]
            abstract, abstract_en = "\n".join(zh_p), "\n".join(en_p)
    keywords = C.split_keywords(_join(kw).replace("\n", " ")) if kw else []
    if not abstract:
        flags.append("abstract_missing_in_source")
    return {"code": code, "title": title, "title_en": title_en, "authors": authors, "authors_en": authors_en,
            "affiliations": affiliations, "abstract": abstract, "abstract_en": abstract_en, "keywords": keywords,
            "page": pno, "flags": flags}


# ---------- 議程 ----------

def _pwords(page):
    return page.extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False)


def _yc(w) -> float:
    return (w["top"] + w["bottom"]) / 2


def _oral_agenda(pdf) -> dict:
    """p.23–28 各場地平行場次議程表（B–G）：編號 → 時段、日期、講者、題目。"""
    out = {}
    for pno in range(23, 29):
        ws = _pwords(pdf.pages[pno - 1])
        head = next(w for w in ws if w["text"] == "講者")
        has_cat = any(w["text"] == "類別" for w in ws)
        sx0, sx1 = head["x0"] - 25, head["x1"] + 25
        times = sorted([w for w in ws if TIME.match(w["text"]) and w["x0"] < 100], key=_yc)
        codes = sorted([w for w in ws if ORAL_CODE.match(w["text"]) and w["x0"] > 450], key=_yc)
        # 日期：時間倒退（13:30 → 9:00）即換下一天；第一天是 1/22
        day, last, tday = 22, None, []
        for t in times:
            hm = tuple(int(x) for x in t["text"].split(":"))
            if last and hm < last:
                day += 1
            last = hm
            tday.append((t, day, "%02d:%02d" % hm))
        title_ws = [w for w in ws if 88 < w["x0"] < sx0 and w["top"] > head["bottom"]]
        for ci, c in enumerate(codes):
            k = min(range(len(tday)), key=lambda j: abs(_yc(tday[j][0]) - _yc(c)))
            t, d, start = tday[k]
            end = tday[k + 1][2] if k + 1 < len(tday) and tday[k + 1][1] == d else None
            # 講者欄：中心落在「講者」標題中心 ±25pt、與編號同列（兩行英文名取上下兩行）
            # 場地 G 沒有類別欄，講者欄是「綦孟柔秘書長（野灣野生動物保育協會）」，取到編號前為止
            sc = (head["x0"] + head["x1"]) / 2
            if has_cat:
                sp = [w for w in ws if abs((w["x0"] + w["x1"]) / 2 - sc) < 25 and w["x1"] < sx1 + 15]
            else:
                sp = [w for w in ws if w["x0"] > head["x0"] - 60 and w["x1"] < c["x0"] - 3]
            sp = sorted([w for w in sp if abs(_yc(w) - _yc(c)) < 9 and w["top"] > head["bottom"]
                         and not re.fullmatch(r"[A-L]\.", w["text"])], key=lambda w: (round(w["top"]), w["x0"]))
            sp = " ".join(w["text"] for w in sp) or None
            # 題目：與此列最接近的時間列之間的文字
            lo = (_yc(codes[ci - 1]) + _yc(c)) / 2 if ci else head["bottom"]
            hi = (_yc(codes[ci + 1]) + _yc(c)) / 2 if ci + 1 < len(codes) else 10_000
            tw = [w for w in title_ws if lo < _yc(w) < hi and not re.match(r"^(主持人|Host|休息|Break|午餐|Lunch)", w["text"])]
            out[c["text"]] = {"code": c["text"], "day": d, "time": f"{start}-{end}" if end else start,
                              "speaker": sp, "agenda_title": " ".join(w["text"] for w in tw), "page": pno}
    return out


def _plenary_agenda(pdf) -> dict:
    """p.22 大會專題演講（場地 A）：依序對應 A02S–A05S（A01 是開幕致詞）。"""
    txt = pdf.pages[21].extract_text(layout=True)
    out, day = {}, 22
    n = 2
    for ln in txt.split("\n"):
        if "1 月 23 日" in ln:
            day = 23
        m = re.search(r"(\d{2}:\d{2})\s*[–-]\s*(\d{2}:\d{2})", ln)
        sp = re.search(rf"([{C.CJK}]{{2,4}})\s+(特聘研究員|研究員|副教授|教授)\s", ln + " ")
        if m and sp:
            if m.group(1) >= "15:00":
                day = 23
            code = f"A{n:02d}S"
            out[code] = {"code": code, "day": day, "time": f"{m.group(1)}-{m.group(2)}", "speaker": sp.group(1),
                         "page": 22}
            n += 1
    return out


def _poster_agenda(pdf) -> dict:
    """p.29–38 海報講者一覽：編號 → 姓名（兩行英文名合併）。"""
    out = {}
    for pno in range(29, 39):
        ws = _pwords(pdf.pages[pno - 1])
        codes = sorted([w for w in ws if POSTER_CODE.match(w["text"])], key=_yc)
        top = next(w for w in ws if w["text"] == "姓名")["bottom"] + 2
        names = [w for w in ws if w["x1"] < 106 and w["top"] > top]
        for ci, c in enumerate(codes):
            lo = (_yc(codes[ci - 1]) + _yc(c)) / 2 if ci else top
            hi = (_yc(codes[ci + 1]) + _yc(c)) / 2 if ci + 1 < len(codes) else 10_000
            nm = sorted([w for w in names if lo < _yc(w) < hi], key=lambda w: (round(w["top"]), w["x0"]))
            out[c["text"]] = {"code": c["text"], "speaker": " ".join(w["text"] for w in nm) or None, "page": pno}
    return out


# ---------- 對應報告者 ----------

def _nkey(s: str) -> str:
    return re.sub(r"[\s\-‐·.]", "", N.fold_compat(s or "").translate(N.VARIANTS)).lower().replace("l", "i")


# 常見姓氏的羅馬拼音（威妥瑪、通用、漢語拼音、閩粵拼法）：議程只有中文講者名、摘要只有英文作者時用
SURNAME = {
    "張": "chang zhang chong cheung", "王": "wang ong wong", "李": "lee li lie", "陳": "chen chan tan chern",
    "林": "lin lim lam", "黃": "huang hwang wong ng", "吳": "wu ng goh", "劉": "liu lau lew", "蔡": "tsai cai choi chua",
    "楊": "yang yeung yong", "許": "hsu xu hsiu koh", "鄭": "cheng zheng chang", "謝": "hsieh xie tse", "郭": "kuo guo kwok",
    "洪": "hung hong", "曾": "tseng zeng tsang", "邱": "chiu qiu chiou", "廖": "liao liu", "賴": "lai", "周": "chou zhou chow",
    "葉": "yeh ye yip", "蘇": "su soo", "莊": "chuang zhuang", "呂": "lu lyu lui lu", "江": "chiang jiang kang",
    "何": "ho he", "蕭": "hsiao xiao siu", "羅": "lo luo law", "高": "kao gao ko", "潘": "pan poon", "簡": "chien jian",
    "朱": "chu zhu", "鍾": "chung zhong", "鐘": "chung zhong", "彭": "peng phang pang", "游": "yu you yu", "詹": "chan zhan",
    "胡": "hu hoo", "施": "shih shi", "沈": "shen sheng", "余": "yu yee", "盧": "lu lo", "梁": "liang leung neoh",
    "趙": "chao zhao", "顏": "yen yan", "柯": "ko ke kho", "翁": "weng", "魏": "wei", "孫": "sun", "戴": "tai dai",
    "范": "fan", "方": "fang", "宋": "sung song", "鄧": "teng deng", "杜": "tu du", "傅": "fu", "侯": "hou",
    "曹": "tsao cao", "薛": "hsueh xue", "丁": "ting ding", "卓": "cho zhuo", "馬": "ma", "董": "tung dong",
    "唐": "tang", "温": "wen", "溫": "wen", "藍": "lan", "蔣": "chiang jiang", "石": "shih shi", "古": "ku gu",
    "紀": "chi ji", "姚": "yao", "連": "lien lian", "馮": "feng fong fung", "歐": "ou", "程": "cheng", "湯": "tang",
    "田": "tien tian", "康": "kang", "姜": "chiang jiang", "汪": "wang", "白": "pai bai", "鄒": "tsou zou",
    "尤": "yu you", "巫": "wu", "涂": "tu", "凃": "tu", "龔": "kung gong", "嚴": "yen yan", "韓": "han",
    "袁": "yuan", "金": "chin jin", "童": "tung tong", "陸": "lu", "夏": "hsia xia", "邵": "shao", "錢": "chien qian",
    "伍": "wu", "倪": "ni", "于": "yu", "譚": "tan tam", "駱": "lo luo", "熊": "hsiung xiong", "任": "jen ren",
    "甘": "kan gan", "秦": "chin qin", "顧": "ku gu", "毛": "mao", "章": "chang zhang", "史": "shih shi",
    "官": "kuan guan", "萬": "wan", "俞": "yu", "雷": "lei", "粘": "nien", "饒": "jao rao", "蒙": "mong meng",
    "韋": "wei", "綦": "chi qi", "可": "ko ke", "易": "yi", "常": "chang", "賀": "ho he", "易": "yi", "尹": "yin",
    "閻": "yen yan", "包": "pao bao", "左": "tso zuo", "向": "hsiang xiang", "辛": "hsin xin", "符": "fu",
    "宮": "kung gong", "衛": "wei", "郝": "hao", "孔": "kung kong", "崔": "tsui cui", "鄔": "wu", "管": "kuan guan",
}


def _syll(given: str) -> int:
    """名字的音節數：有連字號的那個字以連字號分（「Sammi Yen-Ting」→ 2），否則以空白分。"""
    hy = [t for t in given.split() if "-" in t]
    return len([t for t in hy[-1].split("-") if t]) if hy else len(given.split())


def _romanized_match(speaker: str, authors, known=None) -> int | None:
    """中文講者名 → 英文作者的索引：姓氏拼音相符；多位相符時再比名字音節數。只接受唯一解。
    known：本屆摘要中雙語並列的姓名（英文鍵 → 中文名集合），已知是別人的英文名先排除。"""
    if len(speaker) < 2 or speaker[0] not in SURNAME:
        return None
    sur = set(SURNAME[speaker[0]].split())
    cands = []
    for i, a in enumerate(authors):
        if N.has_cjk(a["name"]):
            continue
        toks = [t for t in re.split(r"\s+", a["name"].strip()) if t]
        if len(toks) < 2:
            continue
        for fam, given in ((toks[-1], " ".join(toks[:-1])), (toks[0], " ".join(toks[1:]))):
            if fam.lower().strip(".,") in sur:
                cands.append((i, _syll(given)))
                break
    if len(cands) == 1:
        return cands[0][0]
    # 多位同姓：排除已知是別人的英文名（同名同姓者可能另有其人，所以只在多位時用）
    cands = [(i, n) for i, n in cands
             if not (known or {}).get(_nkey(authors[i]["name"])) or speaker in known[_nkey(authors[i]["name"])]]
    if len(cands) == 1:
        return cands[0][0]
    exact = [i for i, n in cands if n == len(speaker) - 1]
    return exact[0] if len(exact) == 1 else None


def _match_one(speaker: str, authors, authors_en, known=None):
    """回傳 (清單, 索引, 對應方式)。"""
    k = _nkey(speaker)
    for lst in (authors, authors_en):
        for i, a in enumerate(lst):
            if _nkey(a["name"]) == k:
                return lst, i, "exact"
    lat = [t for t in re.split(r"\s+", speaker) if t and not N.has_cjk(t)]
    if lat and not N.has_cjk(speaker):
        # 「Manupa Pabasara」「Karthikeyan A」「Putra Joni Johanda」：每個字都是作者名的一部分（或縮寫）
        for lst in (authors, authors_en):
            for i, a in enumerate(lst):
                toks = [_nkey(t) for t in re.split(r"[\s]+", a["name"]) if t]
                ok = all(any(_nkey(s) == t or (len(_nkey(s)) == 1 and t.startswith(_nkey(s))) for t in toks) for s in lat)
                if ok and any(_nkey(s) in toks for s in lat):
                    return lst, i, "partial"
    if N.has_cjk(speaker) and re.fullmatch(f"[{C.CJK}]+", speaker):
        # 議程與摘要差一字（「李承翰」／「李陳翰」）
        for lst in (authors, authors_en):
            for i, a in enumerate(lst):
                n = a["name"]
                if len(n) == len(speaker) >= 2 and sum(x != y for x, y in zip(n, speaker)) == 1 and n[0] == speaker[0]:
                    return lst, i, "one_char_diff"
        for lst in (authors_en, authors):
            j = _romanized_match(speaker, lst, known)
            if j is not None:
                return lst, j, "romanized"
    return None, None, None


def _mark_presenter(authors, authors_en, speaker, known=None) -> list[str]:
    """把議程的報告者對回作者清單，回傳旗標。報告者欄可能有兩人（「梁亦君 周俞君」）或附括號中文名。"""
    if not speaker:
        return []
    for a in authors:
        # 場地 G：「綦孟柔秘書長（野灣…）」以作者名為前綴
        if N.has_cjk(a["name"]) and len(a["name"]) >= 2 and speaker.startswith(a["name"]) and len(speaker) > len(a["name"]) + 1:
            a["presenter"] = True
            return []
    names = [speaker]
    pm = _PAREN.match(speaker)
    if pm:
        names = [pm.group(2), pm.group(1)]
    elif re.fullmatch(f"[{C.CJK}]{{2,4}}(\\s+[{C.CJK}]{{2,4}})+", speaker):
        names = speaker.split()
    flags, found = [], 0
    for nm in names:
        lst, i, how = _match_one(nm.strip(), authors, authors_en, known)
        if lst is None:
            continue
        found += 1
        for other in (authors, authors_en):
            if i < len(other) and (other is lst or len(other) == len(lst)):
                other[i]["presenter"] = True
        if how == "romanized":
            flags.append("presenter_by_romanization")
        elif how == "one_char_diff":
            flags.append("presenter_name_differs")
        if pm:
            break
    if not found:
        flags.append("presenter_not_in_authors")
    return flags


def extract(cfg) -> list[dict]:
    import pdfplumber

    logging.getLogger("pdfminer").setLevel(logging.ERROR)  # 「Could not get FontBBox」警告
    path = _path(cfg)
    pdf = pdfplumber.open(str(path))
    agenda = {**_plenary_agenda(pdf), **_oral_agenda(pdf), **_poster_agenda(pdf)}
    parsed = {}
    for pno in range(52, len(pdf.pages) + 1):
        p = _parse_page(pdf.pages[pno - 1], pno)
        if p:
            parsed[p["code"]] = p
    codes = list(parsed) + [c for c in agenda if c not in parsed]
    known: dict[str, set] = {}
    for p in parsed.values():
        if len(p["authors"]) == len(p["authors_en"]):
            for a, b in zip(p["authors"], p["authors_en"]):
                known.setdefault(_nkey(b["name"]), set()).add(a["name"])
    # 主題演講（S）的分類：同場地下一個非 S 編號的分類
    oral_sorted = sorted(c for c in codes if ORAL_CODE.match(c))
    # 原始檔排版錯誤：整組單位與前面某篇相同、作者卻完全不同（C09D 的單位是 C07D 的），單位不可信
    seen_aff: dict[tuple, str] = {}
    for code in sorted(parsed, key=lambda c: parsed[c]["page"]):
        p = parsed[code]
        k = tuple(p["affiliations"])
        if len(k) >= 3 and k in seen_aff:
            q = parsed[seen_aff[k]]
            if not {a["name"] for a in q["authors"]} & {a["name"] for a in p["authors"]}:
                # 作者完全不同（同實驗室的兩篇單位相同是正常的）：清掉單位與編號
                p["flags"].append("affiliations_copied_in_source")
                p["affiliations"] = []
                for a in p["authors"] + p["authors_en"]:
                    a["affil"] = []
                    a.pop("corresponding", None)
        else:
            seen_aff[k] = code
    out = []
    for code in codes:
        p = parsed.get(code)
        ag = agenda.get(code, {})
        extra = {"month": 1, "day": ag.get("day"), "time": ag.get("time"), "presenter_name": ag.get("speaker")}
        if POSTER_CODE.match(code):
            kind, session, room = "poster", TOPIC[code[1]], POSTER_ROOM
            extra.update(day=22, time=None)
        else:
            room = ROOM[code[0]]
            if code[0] == "A":
                kind, session = "keynote", SESSION_A
            elif code[0] == "G":
                kind, session = "oral", SESSION_G
            elif code[3] == "S":
                kind = "keynote"
                nxt = next((c for c in oral_sorted if c[0] == code[0] and c > code and c[3] != "S"), None)
                session = TOPIC[nxt[3]] if nxt else None
            else:
                kind, session = "oral", TOPIC[code[3]]
        if not p:
            out.append(C.record(code=code, type=kind, session=session, title=ag.get("agenda_title") or None,
                                authors=[{"name": ag["speaker"], "affil": [], "presenter": True}] if ag.get("speaker") else [],
                                file=PDF, page=ag.get("page"), flags=["abstract_missing_in_source"], room=room, **extra))
            continue
        flags = list(p["flags"])
        flags += _mark_presenter(p["authors"], p["authors_en"], ag.get("speaker"), known)
        if code[0] == "G":
            extra["presenter_name"] = next((a["name"] for a in p["authors"] if a["presenter"]), extra["presenter_name"])
        if code not in agenda:
            flags.append("not_in_agenda")
        out.append(C.record(code=code, type=kind, session=session, title=p["title"], title_en=p["title_en"],
                            authors=p["authors"], authors_en=p["authors_en"], affiliations=p["affiliations"],
                            abstract=p["abstract"], abstract_en=p["abstract_en"], keywords=p["keywords"],
                            file=PDF, page=p["page"],
                            flags=flags, room=room, **extra))
    return out
