"""2018：摘要集 PDF（定稿）為主，LISTOF_* 上傳清單（投稿版）為輔。

來源與權威：
  * `2018年動物行為與生態研討會摘要集.pdf`（印刷定稿）：每篇頁首印有議程編號
    （AO1_0、FBO3、LO2、NO4、AP12…），題目、作者、單位、摘要、關鍵字都以此為準。
    含大量相容漢字（U+F9xx），一律經 common.clean_* 正規化。
  * `2018CABEAbstract LIST/LISTOF_SYPOSIUM` / `LISTOF_POSTER`（線上議程系統的上傳清單）：
    只用來 (1) 校正摘要集印錯的編號（重複、跨組），(2) 定位摘要內文起點，
    (3) 摘要集抽不出摘要時才退用其 Description。清單裡的 email／電話一律不輸出。
  * `SYMPOSIUM_學生報告名單.xlsx`：場次代碼 → 組別（session），與報名清冊的「報告組別」一致。

發表形式：編號中的 O = 口頭（含 ESRI 特生中心專區、FBO 林務局專區、LO 在地研究、NO 神經行為學），
P = 海報；Keynote I／II 為 keynote。
"""

from __future__ import annotations

import re

from . import common as C
from .. import normalize as N

YEAR = 2018
ABSTRACT_LEVEL = "digital"
STAR = "corresponding"  # 作者名旁 * 是通訊作者（少數摘要註明「＊通訊作者」，其餘未說明，保守視為通訊作者），報告者另以議程／主總表為準

BOOK = "2018年動物行為與生態研討會摘要集.pdf"
LIST_DIR = "2018CABEAbstract LIST"

# 組別代碼（口頭與海報共用字母，已以報名清冊「報告組別」核對）
TOPIC = {
    "A": "行為生態學", "B": "動物形態與功能", "C": "生理生態學", "D": "族群與群聚生態學",
    "E": "保育生態學", "F": "系統分類、族群遺傳與演化", "G": "動物與其它生物之交互關係",
    "H": "產業與教育",
}
SPECIAL = {"ESRI": "特生中心專區", "FBO": "林務局專區", "LO": "在地研究", "NO": "神經行為學"}
# 摘要集印錯、但議程表（SYMPOSIUM_學生報告名單）與 LISTOF 一致的場次代碼
CODE_FIX = {"FO4_": "FO1_", "GO_": "GO1_"}

_CODE_LINE = re.compile(r"^(?:[A-Z]{1,4}\d*(?:_\d+)?|Keynote\s+I{1,3})$")
_SECTION = re.compile(r"^(Sy(?:m)?posium\s+[IVX]+|ESRI\s|林務局|在地研究|神經行為學|海報論文)")
_KW = re.compile(r"^\s*(?:[【\[(（]?\s*(?:關\s*鍵\s*[字詞](?:\s*詞)?|key\s*-?\s*words?)\s*[】\])）]?\s*"
                 r"(?:[(（]\s*key\s*-?\s*words?\s*[)）])?\s*[:：]|[:：]\s*\S)", re.I)
_KW_EN = re.compile(r"^\s*key\s*-?\s*words?", re.I)
_REFS = re.compile(r"^\s*(參考文獻|引用文獻|文獻|references?|literature\s+cited|overview\s*:|research\s+articles\s*:)\s*[:：]?\s*$", re.I)
_INST = re.compile(r"大學|學院|研究所|學系|研究院|研究中心|中心|博物館|試驗所|管理處|動物園|協會|基金會|公司|學會|分署|林管處|"
                   r"(?i:department|university|institute|college|school|museum|academia|center|centre|"
                   r"council|zoo|laboratory|program|bureau|foundation|association)")
_CUT = re.compile(r"(?i)[。.,，;；:：]?\s*(通訊作者|聯絡作者|聯絡人|corresponding|e-?mail|電話|tel[:：.]|fax|傳真|"
                  r"地址|address|https?://|www\.).*$")
_MARKMAP = str.maketrans({"︰": "：", "∗": "*", "†": "", "‡": "", "０": "0", "１": "1", "２": "2", "３": "3", "４": "4",
                          "５": "5", "６": "6", "７": "7", "８": "8", "９": "9"})
_NOISE = re.compile(r"^[\d０-９\s,，、*＊#.;；:：]+$")
_CJK_NAME = re.compile(f"^[{C.CJK}]{{2,5}}$")
_EN_STOP = re.compile(r"\b(of|the|in|on|for|to|with|by|from|at|as|is|are|a|an|its|their|between|under|"
                      r"using|via|into|other|than|do|does|how|what|why|when|The|Effects?|Study|How|What)\b")


# ---------- 原始檔 ----------

def _norm(s: str) -> str:
    s = N.fold_compat(s or "").translate(N.VARIANTS)
    return re.sub(r"[\W_]+", "", s).lower()


def _tkey(s: str) -> str:
    s = _norm(s).replace("台", "臺")
    return s


def _lists(base):
    """LISTOF 口頭／海報清單：code → {name, title, desc}。"""
    import openpyxl

    out = {}
    for fn, kind in (("LISTOF_SYPOSIUM.xls.xlsx", "oral"), ("LISTOF_POSTER.xls.xlsx", "poster")):
        wb = openpyxl.load_workbook(base / LIST_DIR / fn, read_only=True)
        rows = list(wb.worksheets[0].iter_rows(values_only=True))[1:]
        for r in rows:
            r = list(r) + [None] * 8
            if not r[0]:
                continue
            if kind == "oral":
                m = re.match(r"\s*([A-Z]+\d*(?:_\d+)?)\s*(\S+)\s+(.*)", str(r[0]))
                if not m:
                    continue
                code, name, title, desc = m.group(1), m.group(2), m.group(3), r[6]
            else:
                m = re.match(r"\s*([A-Z]+\d+)\s*(.*)", str(r[0]))
                if not m:
                    continue
                code, name, title, desc = m.group(1), m.group(2), r[1], r[2]
            out[code] = {"code": code, "kind": kind, "name": name, "title": str(title or ""),
                         "desc": str(desc or "")}
    return out


def _book_records(path):
    """摘要集 → [{code, page, lines, section}]（續頁接在前一篇後面；去掉頁碼行）。"""
    pages = C.pdf_pages(path, layout=True)
    recs, cur, section = [], None, None
    for pno, txt in enumerate(pages, 1):
        txt = N.fold_compat(txt).translate(N.VARIANTS).translate(_MARKMAP)
        lines = txt.split("\n")
        while lines and not lines[-1].strip():
            lines.pop()
        if lines and re.fullmatch(r"\s*\d{1,3}\s*", lines[-1]):
            lines.pop()
        nonblank = [l.strip() for l in lines if l.strip()]
        if not nonblank:
            continue
        first = nonblank[0]
        if pno <= 6:  # 封面、議程、目錄
            continue
        if _SECTION.match(first) and len(nonblank) <= 2:
            section = first
            cur = None
            continue
        if _CODE_LINE.match(first):
            i = next(k for k, l in enumerate(lines) if l.strip())
            cur = {"code": first, "page": pno, "lines": lines[i + 1:], "section": section}
            recs.append(cur)
        elif cur is not None:
            cur["lines"].extend(lines)
    return recs


# ---------- 欄位解析 ----------

def _join(lines) -> str:
    """接回硬換行；行尾連字號保留並直接相連（Word 排版不自動斷字）。"""
    out = []
    for ln in lines:
        s = ln.strip()
        if out and s and re.search(r"[A-Za-z]-$", out[-1]):
            out[-1] = out[-1] + s
        else:
            out.append(s)
    return C.join_lines(out)


def _indent(s: str) -> int:
    return len(s) - len(s.lstrip(" "))


def _strip_marks(s: str) -> str:
    return re.sub(r"[\d０-９*＊#]+", "", s)


# 常見姓氏（判斷沒有上標的短行是不是作者名，避免把題目尾巴「之角色」「游泳行為」當成作者）
_SURNAMES = set(
    "王李張劉陳楊黃趙吳周徐孫馬朱胡郭何高林羅鄭梁謝宋唐許韓馮鄧曹彭曾蕭田董袁潘于蔣蔡余杜葉程蘇魏呂丁任沈"
    "姚盧姜崔鍾譚陸汪范金石廖賈夏韋付方白鄒孟熊秦邱江尹薛閻段雷侯龍史陶黎賀顧毛郝龔邵萬錢嚴覃武戴莫孔向湯"
    "常溫康施文牛樊葛邢安齊易喬伍龐顏倪莊聶章魯岳翟殷詹申歐耿關蘭焦俞左柳甘祝包寧尚符舒阮柯紀梅童凌畢單季裴"
    "霍涂成苗谷盛曲翁冉駱藍路游辛靳管柴蒙鮑華喻祁蒲房滕屈饒解牟艾尤陽時穆農司卓古吉繆簡車項連芮仲巫卜粘鄞官"
    "練凃宮佘麥鐘賴洪胥諶塗傅鄔闕冼衛費談鄺甯鄢闞楚卞柏姬隋竇宗婁危刁臧荊戚樂鞠雲晏竺茅習黨邊扈燕冷辜利池桂"
    "酈戈帥郁況宣寇師沙巴弓牧隆奚經裘伏印鈕端中鈴佐山田井上小松村木森川原")


def _is_name_tok(t: str) -> bool:
    return bool(t) and (t[0] in _SURNAMES or t[:2] in ("歐陽", "張簡", "司馬", "諸葛", "范姜", "上官"))


def _zh_names(s: str):
    """整行是中文姓名清單（可帶上標）→ 姓名數；否則 0。"""
    s = N.fold_compat(s).strip()
    s = re.sub(r"(?<=\d)C\b", "*", s)
    if not N.has_cjk(s):
        return 0
    if re.search(r"[A-Za-z]", s):
        # 中文作者行夾英文姓名（「陳姵如 1*、Gregor Belušič2、蟻川謙太郎 1」）
        toks = [t.strip(" ,") for t in re.split(r"[、，；;,]+", _strip_marks(s)) if t.strip(" ,")]
        lat = [t for t in toks if re.fullmatch(r"[A-Z][^\s]+(?: [A-Z][^\s]+){1,3}", t)]
        cjk = [t for t in toks if t not in lat]
        if not lat or not cjk or not all(re.fullmatch(f"[{C.CJK}ꞏ·・]{{2,10}}", t) for t in cjk) \
                or not any(_is_name_tok(t) for t in cjk):
            return 0
        return len(toks)
    toks = [t.strip() for t in re.split(r"[、，,；;\s]+", _strip_marks(s)) if t.strip()]
    if not toks:
        return 0
    if all(re.fullmatch(f"[{C.CJK}]{{1,5}}|[{C.CJK}]{{2,5}}[ꞏ·・][{C.CJK}]{{1,5}}", t) for t in toks):
        # 中文題目也可能是短句：姓名清單裡每個 token 都很短，且大多以常見姓氏開頭
        if len(toks) == 1 and len(toks[0]) > 4:
            return 0
        full = [t for t in toks if len(t) >= 2]
        if not full or sum(1 for t in full if _is_name_tok(t)) < max(1, (len(full) + 1) // 2):
            return 0
        return len(toks)
    return 0


def _en_names(s: str) -> bool:
    s = N.fold_compat(s).strip()
    if N.has_cjk(s) or not re.search(r"[A-Za-z]", s):
        return False
    s = re.sub(r"(?<=[\d*])and\b", " and", s)
    s2 = re.sub(r"\b(?:and|&)\b|&", ",", _strip_marks(s))
    s2 = re.sub(r"\bDr\.?\s*", "", s2)
    chunks = [c.strip(" .") for c in re.split(r"[,，、]", s2) if c.strip(" .")]
    if not chunks:
        return False
    if _EN_STOP.search(s) or _INST.search(s):
        return False
    for c in chunks:
        words = c.split()
        if not 1 <= len(words) <= 6:
            return False
        if not re.fullmatch(r"[A-Z][^\W\d_'’\-.]*[^\W\d_'’\-.]*(?:[-'’.][^\W\d_]*)*\.?", words[0]):
            return False
        if not all(re.fullmatch(r"[^\W\d_][^\W\d_'’\-.]*(?:[-'’.][^\W\d_]*)*\.?|-[A-Z][a-z]+", w) for w in words):
            return False
    return True


def _split_mixed(s: str):
    """「顏聖紘 ,Shen-Horn Yen」「賴文崧, Wen-Sung Lai」→ (中文部分, 英文部分)。"""
    s = s.strip()
    toks = [t.strip() for t in re.split(r"[、，]", s) if t.strip()]
    pairs = [re.match(f"^([{C.CJK}]{{2,5}})\\s*([\\d,*＊]*)\\s+([A-Za-z][A-Za-z\\- .]+?)\\s*([\\d,*＊]*)$", t) for t in toks]
    if len(toks) >= 2 and all(pairs):
        # 「李文珍 Wen-Chen Lee、方文揚 Wen-Yang Fang」
        return ("、".join(m.group(1) + (m.group(2) or m.group(4)) for m in pairs),
                ", ".join(m.group(3) + (m.group(4) or m.group(2)) for m in pairs))
    m = re.match(f"^([{C.CJK}]{{2,5}})\\s*[（(]([A-Za-z][^)）]*)[)）]\\s*([\\d,*＊]*)$", s)
    if m:
        return m.group(1) + m.group(3), m.group(2).replace(",", "") + m.group(3)
    m = re.match(f"^([{C.CJK}\\d\\s,，、*＊#]+?)\\s*[,，]?\\s*([A-Za-z].*)$", s)
    if m and _zh_names(m.group(1)) and _en_names(m.group(2)):
        return m.group(1), m.group(2)
    return None


def _is_pii(s: str) -> bool:
    return bool(C.is_pii_line(s) or re.search(r"https?://|www\.", s))


def _header(lines):
    """題目、作者、單位行。回傳 (title_lines, zh_auth, en_auth, affil_lines)。"""
    H = []
    for l in lines:
        l = C.EMAIL.sub("", l)
        l = re.sub(r"[(（]\s*[)）]", "", l)
        l = re.sub(r"\s*等\s*\d+\s*人\s*$", "", l)
        l = re.sub(r",?\s*\b(Professor|Prof\.)\s*$", "", l)
        l = l.strip()
        m = re.fullmatch(r"[(（]([A-Za-z][^()（）]*)[)）]", l)
        if m and _en_names(m.group(1)):
            l = m.group(1)
        if l:
            H.append(l)
    title, zh, en, affil = [], [], [], []
    i = 0
    n = len(H)

    def follows(nxt: str) -> bool:
        return (not nxt or _en_names(nxt) or bool(_split_mixed(nxt)) or bool(_INST.search(nxt))
                or bool(_NOISE.match(nxt)) or _is_pii(nxt) or bool(_SLASH.match(nxt)))

    # 題目：直到第一個作者行
    while i < n:
        s = H[i]
        nxt = H[i + 1] if i + 1 < n else ""
        if title and not re.search(r"[─—\-:：、，(（]$", title[-1]):
            if _split_mixed(s) or _SLASH.match(s) or _INST_NAME.match(s):
                break
            k = _zh_names(s)
            if k and (re.search(r"[\d*＊]", s) or follows(nxt)):
                break
            if _en_names(s) and (re.search(r"[\d*＊]| and ", s) or (not _zh_names(nxt) and (
                    "," in s or _INST.search(nxt) or _NOISE.match(nxt) or _is_pii(nxt) or not nxt))):
                break
        title.append(s)
        i += 1
    if i >= n:
        # 找不到作者行：題目只取第一個區塊
        blocks, cur = [], []
        for l in lines:
            if l.strip():
                cur.append(l.strip())
            elif cur:
                blocks.append(cur)
                cur = []
        if cur:
            blocks.append(cur)
        if not blocks or (len(blocks[0]) >= 4 and sum(len(x) for x in blocks[0]) > 200):
            return [], [], [], []  # 第一個區塊就是內文：摘要集沒有印題目
        title = blocks[0][:3]
        return title, [], [], [l for b in blocks[1:] for l in b]
    # 作者前一行若是單位（「野聲環境生態顧問有限公司 / 姜博仁」）
    if len(title) >= 2 and re.search(r"有限公司|大學|研究所|學系|研究中心|University|Institute|Department", title[-1]) \
            and not re.search(r"[?？]$", title[-1]):
        affil.append(title.pop())
    # 作者（中文、英文；可能跨行，夾雜只有上標的雜訊行）
    while i < n:
        s = H[i]
        mixed = _split_mixed(s)
        sl = _SLASH.match(s)
        inm = _INST_NAME.match(s)
        if inm and not zh and not en:
            affil.append(inm.group(1))
            zh.append(inm.group(2))
        elif mixed:
            zh.append(mixed[0])
            en.append(mixed[1])
        elif sl:
            zh.append(sl.group(1) + "、")
            affil.append(sl.group(2))
        elif _NOISE.match(s):
            j = i + 1
            while j < n and _NOISE.match(H[j]):
                j += 1
            nxt = H[j] if j < n else ""
            if not (_zh_names(nxt) or _en_names(nxt) or _split_mixed(nxt) or re.match(r"^[、，,]", nxt)):
                break
        elif (not en or not zh) and (_zh_names(s) or (zh and re.match(r"^[、，,]", s) and N.has_cjk(s) and not _INST.search(s))):
            zh.append(s)
        elif _en_names(s) or (en and _en_names(s.lstrip(", "))):
            en.append(s)
        else:
            break
        i += 1
    return title, zh, en, affil + H[i:]


_INST_NAME = re.compile(f"^(.*(?:學會|協會|大學|學系|研究所|中心|公司))\\s+([{C.CJK}]{{2,4}})$")
_SLASH = re.compile(f"^([{C.CJK}]{{2,4}})\\s*[/／]\\s*(.+)$")


def _split_title(lines):
    zh, en = [], []
    if lines and not N.has_cjk(lines[0]) and any(N.has_cjk(l) for l in lines):
        k = next(i for i, l in enumerate(lines) if N.has_cjk(l))
        if not any(N.has_cjk(l) for l in lines[k:]) or all(N.has_cjk(l) for l in lines[k:]):
            en, zh = lines[:k], lines[k:]
        else:
            zh = lines
    else:
        for s in lines:
            if zh and not en and not N.has_cjk(s) and re.match(r"[A-Z0-9]", s) and N.has_cjk(" ".join(zh)) \
                    and not re.search(r"[(（][^)）]*$", zh[-1]):
                en.append(s)
            elif en:
                en.append(s)
            else:
                zh.append(s)
    t = _join(zh).replace("\n", " ") if zh else None
    te = _join(en).replace("\n", " ") if en else None
    if te:
        te = re.sub(r"^[(（]\s*(.*?)\s*[)）]$", r"\1", te)
        te = re.sub(r"\s+\d{1,2}$", "", te)
    if t and not te:
        m = re.match(r"^(.*[" + C.CJK + r"].*?)\s*[（(]([A-Za-z][^（()）]*(?:\s+\S+){3,})[)）]\s*$", t)
        if m and not N.has_cjk(m.group(2)):
            t, te = m.group(1), m.group(2)
    if t:
        t = re.sub(r"^\s*題目\s*[:：]\s*", "", t)
        t = re.sub(r"-{2,}\s*", "──", t) if re.search(r"-{3,}", t) else t
    if not t:
        t, te = te, None
    return (C.clean_title(t) if t else None), (C.clean_text(te, tai=False) if te else None)


def _authors(zh_lines, en_lines):
    zh_txt = C.join_lines([N.fold_compat(z).translate(str.maketrans("０１２３４５６７８９", "0123456789"))
                           for z in zh_lines]).replace("\n", "")
    zh_txt = re.sub(r"(\d)C\b", r"\1*", zh_txt)
    zh_txt = re.sub(f"([、，,])\\s*(\\d{{1,2}}\\*?)\\s+([{C.CJK}]{{2,4}})", r"\1\3\2", zh_txt)
    zh_txt = re.sub(f"([\\d*])\\s*(?=[{C.CJK}])", r"\1、", zh_txt)
    zh_txt = re.sub(r"(?<=[" + C.CJK + r"])(教授|博士|老師|副教授|研究員)(?=[\s、，,\d*]|$)", "", zh_txt)
    zh_txt = re.sub(r"[、，,]\s*(?=[、，,]|$)", "", zh_txt)
    # 上標排在名字前（"邱啟誠*1"）
    zh_txt = re.sub(r"\*\s*(\d)", r"\1*", zh_txt)
    authors = C.split_authors(zh_txt) if zh_txt else []
    en_txt = _join(en_lines).replace("\n", " ") if en_lines else ""
    en_txt = re.sub(r"\bDr\.?\s*", "", en_txt)
    authors_en = []
    if en_txt:
        en_txt = re.sub(r"\s*&\s*", ", ", en_txt)
        parts = C.split_authors(en_txt)
        # "Tzu-Ying, Yu" / "Cheng, I-Jiunn"：姓、名被逗號拆開 → 合併
        merged = []
        for a in parts:
            if merged and " " not in a["name"] and " " not in merged[-1]["name"] \
                    and not merged[-1]["affil"] and not merged[-1]["presenter"]:
                prev = merged.pop()
                a = {**a, "name": f"{prev['name']} {a['name']}"}
            merged.append(a)
        authors_en = merged
    if authors and authors_en and len(authors) != len(authors_en):
        authors_en = []
    if not authors and authors_en:
        authors, authors_en = authors_en, []
    if authors and authors_en:
        # 中文行沒有上標、英文行有：沿用英文的單位編號與報告者標記
        for a, b in zip(authors, authors_en):
            if not a["affil"] and b["affil"]:
                a["affil"] = b["affil"]
            if b["presenter"] and not a["presenter"]:
                a["presenter"] = True
    return authors, authors_en


def _affiliations(lines):
    if not lines:
        return []
    # 兩欄並排的單位（上一行是「1      2」）：拆成「1 單位一」「2 單位二」
    fixed = []
    k = 0
    while k < len(lines):
        l = lines[k].strip()
        nums = re.findall(r"\d{1,2}", l)
        if _NOISE.match(l) and len(nums) >= 2 and k + 1 < len(lines):
            cols = re.split(r"\s{4,}", lines[k + 1].strip())
            if len(cols) == len(nums):
                fixed += [f"{n} {c}" for n, c in zip(nums, cols)]
                k += 2
                continue
            # 編號擠在同一行、單位文字跨行：以「）中文」切開，數量相符才採用
            j = k + 1
            while j < len(lines) and not _NOISE.match(lines[j].strip()):
                j += 1
            body = _join([x.strip() for x in lines[k + 1:j]]).replace("\n", " ")
            parts = re.split(f"(?<=[）)])\\s*(?=[{C.CJK}])", body)
            if len(parts) == len(nums):
                fixed += [f"{n} {c}" for n, c in zip(nums, parts)]
                k = j
                continue
        fixed.append(l)
        k += 1
    lines = fixed
    v = _join([l for l in lines if l.strip()]).replace("\n", " ")
    v = re.sub(r"(?i)e-?mail\s*[:：]?\s*(" + C.EMAIL.pattern + r"[\s,;，；]*)+", " ", v)
    v = C.EMAIL.sub(" ", v)
    v = re.sub(r"(?i)(https?://|www\.)\S+", " ", v)
    v = re.sub(r"(?i)\be-?mail\s*[:：]?", " ", v)
    v = re.sub(r"(?i)[。.,，]?\s*(通訊作者|聯絡作者|聯絡人|corresponding\s+author)\s*[:：,，]?", " ", v)
    m = re.search(r"(?i)[。.,，;；]?\s*(電話|tel[:：.]|fax|傳真|地址|address)", v)
    if m:
        v = v[:m.start()]
    v = C.strip_pii(v)
    v = re.sub(r"[,，]\s*\d{3,6}\s*(?=[,，])", "", v)          # "Taipei, 11677, Taiwan"
    v = re.sub(r"(?<=[A-Za-z])\s+\d{5,6}(?=\s*[,，.])", "", v)   # "Taipei 10617,"
    v = re.sub(r"\s+", " ", v).strip()
    v = re.sub(r"^[*＊#\s]+", "", v)
    # 開頭重複的上標（"1* 1 國立…"）只留最後一個
    v = re.sub(r"^(?:\d{1,2}\*?\s+)+(?=\d{1,2}\*?\s*[^\d\s])", "", v)
    num = r"(\d{1,2})\*?"
    items = []
    if re.match(r"^\d{1,2}\*?\s*[^\d\s.,]", v):
        # 編號在單位前：「1 國立…）2 東海…」
        parts = re.split(r"(?:(?<=^)|(?<=[)）\s,，、；;.])|(?<=[" + C.CJK + r"](?=\d{1,2}\*?\s+[" + C.CJK + r"])))"
                         + num + r"(?=\s*[^\d\s.,%)）])", v)
        for k in range(1, len(parts) - 1, 2):
            items.append((int(parts[k]), parts[k + 1]))
    elif re.search(r"[^\d\s]\s*\d{1,2}\*?\s*[、；;,，]?\s*$", v):
        # 編號在單位後：「…University)1、中央研究院…2」
        parts = re.split(r"(?<=[^\d\s(（])\s*" + num + r"(?=\s*[、；;,，]|\s*$|\s*[^\d\s.,%])", v)
        for k in range(1, len(parts), 2):
            items.append((int(parts[k]), parts[k - 1]))
    else:
        segs = re.split(r"\s*[；;]\s*", v)
        if len(segs) == 1:
            # 沒有編號：依原始行切開（前一行以單位字尾結束、下一行以中文開頭）
            raw = [re.sub(r"\s+", " ", l).strip() for l in lines if l.strip() and not C.is_pii_line(l)]
            segs, cur = [], ""
            for l in raw:
                if cur and re.search(r"[系所心會館處院學園室局司組）)]$", cur) and re.match(f"[{C.CJK}]", l):
                    segs.append(cur)
                    cur = l
                else:
                    cur = _join([cur, l]).replace("\n", " ") if cur else l
            if cur:
                segs.append(cur)
            if len(segs) == 1:
                segs = re.split(f"(?<=[）)])\\s*(?=[{C.CJK}])", v)
        items = [(k + 1, x) for k, x in enumerate(segs)]
    out: dict[int, str] = {}
    for k, x in items:
        x = re.sub(r"[；;,，、]\s*\d{1,2}\*?\s*$", "", x.strip())
        x = x.strip(" ,，、；;。.")
        x = re.sub(r"^(副研究員|研究員|教授|副教授|助理教授|Professor|Dr\.)\s*", "", x)
        x = re.sub(r"\s*(特聘教授|副研究員|研究員|副教授|助理教授|教授|退休研究員)$", "", x)
        if not x or not re.search(f"[{C.CJK}A-Za-z]{{2}}", x):
            continue
        if k in out and N.has_cjk(out[k]) and not N.has_cjk(x):
            continue  # 中文單位之後重複列出的英文對照
        if k in out or k > 30:
            k = (max(out) + 1) if out else 1
        out[k] = x
    return [C.clean_text(out[k]) for k in sorted(out)]


def _abstract_start(lines, after: int, desc: str | None, fallback: bool = True):
    """摘要內文第一行的索引。先用投稿版摘要的開頭定位，再退用版面判斷。"""
    if desc:
        d = _norm(desc)
        first = next((i for i, l in enumerate(lines) if l.strip()), 0)
        for n in (40, 16, 8):
            if len(d) < n:
                continue
            for i in range(after, len(lines)):
                if n < 40 and i == first:
                    continue  # 摘要開頭重複題目時，不要停在題目行
                ln = _norm(lines[i])
                if not ln or not d.startswith(ln[:min(len(ln), n)]):
                    continue
                window = "".join(_norm(x) for x in lines[i:i + 6])
                if window[:n] == d[:n]:
                    return i
    if not fallback:
        return None
    # 版面：空行分隔的區塊中，第一個「多行且多數從左邊界開始」的區塊
    blocks, cur = [], []
    for i in range(after, len(lines)):
        if lines[i].strip():
            cur.append(i)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    for b in blocks:
        body = [lines[i] for i in b]
        if len(body) >= 3 and sum(1 for l in body if _indent(l) <= 1) >= max(2, len(body) // 2) \
                and sum(1 for l in body if _INST.search(l)) < len(body) / 2 and not _KW.match(body[0]):
            k = 0
            while k < len(b) - 2 and (_INST.search(lines[b[k]]) or _is_pii(lines[b[k]]) or _indent(lines[b[k]]) >= 10):
                k += 1
            return b[k]
    return None


_FWP = "，。、；：！？（）「」『』"


def _tight(t: str) -> str:
    """排版撐開的全形標點兩側空白（「等 ， 來」「（ condition」）。"""
    t = re.sub(f"(?<=[{C.CJK}{_FWP}])[ \t]+(?=[{_FWP}])", "", t)
    t = re.sub(f"(?<=[{_FWP}])[ \t]+(?=[{C.CJK}{_FWP}])", "", t)
    t = re.sub(r"(?<=[（「])[ \t]+|[ \t]+(?=[）」])", "", t)
    return t


def _body(lines):
    """摘要區 → (abstract, abstract_en, keywords, keywords_en)。"""
    paras, kws = [], []
    in_kw = None
    gap = False
    for ln in lines:
        if _REFS.match(ln):
            break
        if not ln.strip():
            if in_kw is not None:
                in_kw = None
            gap = True
            continue
        if _KW.match(ln):
            in_kw = [ln.strip()]
            kws.append(in_kw)
            continue
        if in_kw is not None:
            in_kw.append(ln.strip())
            continue
        if C.is_pii_line(ln) and len(ln.strip()) < 80:
            continue
        if gap and paras and paras[-1] and N.has_cjk(ln) != N.has_cjk(paras[-1]):
            paras.append("")  # 空行後換語言：中英文摘要分段
        gap = False
        paras.append(ln)
    text = None
    if paras:
        base = min(_indent(b) for b in paras if b)
        out = []
        for i, b in enumerate(paras):
            if i and b and _indent(b) >= base + 2 and out[-1] != "":
                out.append("")
            out.append(b)
        text = C.clean_abstract(_tight(_join(out)))
    abstract, abstract_en = text, None
    if text and "\n" in text:
        # 中文摘要後接英文摘要
        ps = text.split("\n")
        k = next((i for i, p in enumerate(ps) if i and not N.has_cjk(p) and N.has_cjk("".join(ps[:i]))
                  and all(not N.has_cjk(q) for q in ps[i:])), None)
        if k:
            abstract, abstract_en = "\n".join(ps[:k]), "\n".join(ps[k:])
        else:
            # 英文摘要在前、中文在後
            k = next((i for i, p in enumerate(ps) if i and N.has_cjk(p) and not N.has_cjk("".join(ps[:i]))
                      and all(N.has_cjk(q) for q in ps[i:])), None)
            if k:
                abstract, abstract_en = "\n".join(ps[k:]), "\n".join(ps[:k])
    kz, ke = [], []
    for k in kws:
        txt = _join(k).replace("\n", " ")
        txt = re.sub(r"^\s*[:：]\s*", "", txt)
        txt = re.sub(r"^\s*關\s*鍵\s*[字詞]\s*(詞\s*)?", "關鍵字", txt)
        is_en = bool(_KW_EN.match(txt)) and not N.has_cjk(txt)
        txt = re.sub(r"^\s*(關鍵[字詞]+)?\s*[(（]?\s*key\s*-?\s*words?\s*[)）]?\s*[:：]?\s*", "", txt, flags=re.I)
        txt = re.sub(r"^\s*關鍵[字詞]+\s*[:：]?\s*", "", txt)
        txt = re.sub(r"([（(])\s+", r"\1", re.sub(r"\s+([）)])", r"\1", txt))
        txt = re.sub(r"\s*[ꞏ·•]\s*", "、", txt)
        vals = C.split_keywords(txt)
        vals = [re.sub(r"\s+(?=[（(])", "", _tight(N.clean_space(v))) if N.has_cjk(v) else N.clean_space(v)
                for v in vals]
        if is_en:
            ke += vals
        else:
            kz += vals
    if abstract and not N.has_cjk(abstract) and ke and not kz:
        kz, ke = ke, []
    return abstract, abstract_en, kz, ke


# ---------- 主程式 ----------

def _type_session(code: str | None, section: str | None):
    if code is None:
        return "keynote", "Keynote"
    m = re.match(r"([A-Z]+?)(O|P)?(\d*)(?:_(\d+))?$", code)
    for pre, name in SPECIAL.items():
        if code.startswith(pre):
            return "oral", name
    letter = code[0]
    kind = "poster" if re.match(r"^[A-H]P\d", code) else "oral"
    return kind, TOPIC.get(letter)


def extract(cfg) -> list[dict]:
    base = C.raw_main(cfg) / "2018"
    lists = _lists(base)
    by_title = {}
    for v in lists.values():
        by_title.setdefault(_tkey(v["title"]), v)
    book = _book_records(base / BOOK)
    book_codes = [b["code"] for b in book]
    out = []
    for idx, b in enumerate(book):
        lines = b["lines"]
        code = b["code"]
        # LISTOF 對應：先用印刷題目的第一個區塊粗配，取得投稿版摘要開頭來定位內文
        lv = None
        first_block = []
        for l in lines:
            if l.strip():
                first_block.append(l.strip())
            elif first_block:
                break
        probe = _norm("".join(first_block))
        for v in lists.values():
            tk = _norm(v["title"])
            if len(tk) >= 6 and tk[:12] in probe:
                lv = v
                break
        start = _abstract_start(lines, 0, lv["desc"], fallback=False) if lv else None
        title_lines, zh, en, rest = _header(lines[:start] if start is not None else lines)
        title, title_en = _split_title(title_lines)
        # LISTOF 對應（題目）
        lv2 = by_title.get(_tkey(title)) if title else None
        if lv2 is None and title:
            import difflib
            tk = _tkey(title)
            best = max(lists.values(), key=lambda v: difflib.SequenceMatcher(None, tk, _tkey(v["title"])).ratio())
            if difflib.SequenceMatcher(None, tk, _tkey(best["title"])).ratio() >= 0.8:
                lv2 = best
        lv = lv2 or lv
        # 編號校正
        if code.startswith("Keynote"):
            code = None
        else:
            for k, v in CODE_FIX.items():
                if code.startswith(k):
                    code = v + code[len(k):]
            dup = book_codes.count(b["code"]) > 1
            odd_group = (re.match(r"^[A-H]P\d", code) and 0 < idx < len(book) - 1
                         and book_codes[idx - 1][0] == book_codes[idx + 1][0] != code[0])
            if (dup or odd_group) and lv and lv["code"] != code:
                code = lv["code"]
        kind, session = _type_session(code, b["section"])
        if start is None:
            # 摘要起點：作者行之後
            n_head = len(title_lines) + len(zh) + len(en)
            seen, after = 0, 0
            for i, l in enumerate(lines):
                if n_head and l.strip():
                    seen += 1
                    if seen >= n_head:
                        after = i + 1
                        break
            start = _abstract_start(lines, after, lv["desc"] if lv else None)
            if start is not None:
                title_lines, zh, en, rest = _header(lines[:start])
                title, title_en = _split_title(title_lines)
        if start is None:
            affil_lines = rest
            abstract = abstract_en = None
            kz = ke = []
        else:
            affil_lines = rest
            abstract, abstract_en, kz, ke = _body(lines[start:])
        authors, authors_en = _authors(zh, en)
        affiliations = _affiliations(affil_lines)
        # 上標「1,2」被排成「12」：超出單位數的多位數編號拆成個位數
        na = len(affiliations)
        pairs = list(zip(authors, authors_en)) if len(authors) == len(authors_en) else [(a, None) for a in authors]
        for a, e in pairs + [(e, None) for e in authors_en]:
            if not any(x > na for x in a["affil"]):
                continue
            if e and e["affil"] and all(1 <= x <= na for x in e["affil"]):
                a["affil"] = list(e["affil"])
                continue
            fixed = []
            for x in a["affil"]:
                if x > na >= 1 and x >= 10 and all(1 <= int(d) <= na for d in str(x)):
                    fixed += [int(d) for d in str(x)]
                else:
                    fixed.append(x)
            a["affil"] = fixed
        if not title_lines:
            lv = lv or lists.get(b["code"])
        if not title_lines and lv:
            # 摘要集只印了摘要（沒有題目、作者）：題目與作者退用 LISTOF
            title, title_en = _split_title([lv["title"]])
            authors = C.split_authors(lv["name"]) if lv["name"] else []
        if not abstract and lv and lv["desc"]:
            # 摘要集抽不出內文：退用投稿版（去掉關鍵字行與個資）
            d = [l for l in lv["desc"].split("\n") if not C.is_pii_line(l)]
            kl = [l for l in d if _KW.match(l)]
            d = [l for l in d if not _KW.match(l)]
            abstract = C.clean_abstract("\n".join(d))
            if kl and not kz:
                _, _, kz, ke = _body(kl)
        out.append(C.record(code=code, type=kind, session=session, title=title, title_en=title_en,
                            authors=authors, authors_en=authors_en, affiliations=affiliations,
                            abstract=abstract, abstract_en=abstract_en, keywords=kz, keywords_en=ke,
                            file=BOOK, page=b["page"]))
    return out
