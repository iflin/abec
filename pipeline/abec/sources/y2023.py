"""2023：第 34 屆（封面 logo「34th 2023」），東海大學人文大樓，2023-01-16～17。

來源：網路資料/2023/2023CABE大會手冊.pdf（466 頁，有文字層）。
- p.3–4 大會議程、p.5–8 場地與壁報地圖、p.24–37 各教室口頭場次表、p.47–57 壁報場次表
  都是圖片（沒有文字層）。時段、教室、競賽與否是人工從圖上讀出，寫在下方 ORAL_SLOTS 等表格。
  議程格子的底色區分「競賽」（橘）與「非競賽」（綠）：1/16 平行場次 1、2 全部是競賽，
  場次 3 的 CO28–36、BO09–12 非競賽，其餘競賽；1/17 平行場次 4、5 全部非競賽。
  壁報沒有逐篇標示競賽（議程只寫 1/16 壁報展示「競賽」、1/17「非競賽」），competition 給 None。
- p.17–23、38–46 為「講者編號與題目一覽表」（有文字層）：編號、報告者姓名、題目。
  報告者姓名用來標 presenter；「因故取消」也從這裡與摘要頁讀。
- p.59–96 開幕／主題／閉幕演講與三個工作坊（陸域保育、風場水下噪音與鯨豚、海洋保育）摘要，
  沒有編號（code=None）。演講 type="keynote"，工作坊 type="oral"、session=工作坊名稱。
- p.98–458 口頭（平行場次 1–5）與壁報摘要，每篇恰好一頁，頁首「平行場次 1_AO01」「壁報_AP01」。

每頁結構（pdftotext 非 layout 模式，閱讀順序較好）：
    頁首（手冊名）→ 編號行 →（因故取消）→ 題目（中文，可能接英文；或只有英文）
    → 作者（上標數字為單位編號）→ 單位「1. …」→「2. 報告者：email」「3. 通訊作者：email」
    → 摘要／Abstract 標題（少數頁沒有）→ 內文 → 關鍵字：… / Keywords: … → 頁碼「98 / 466」

上標的幾種排法：
- 緊接在名字後（「李維祐 1*、藍國瑋 1」），一般情形。
- 上標被排到別行：作者行沒有數字，單位之後另有一串只有數字的行（「1」「2」「3」「4, 5」），
  行數與作者數相同時依序配給作者（p.72、73、185 等）。
- 單位編號單獨一行、排在單位文字之前或成串（「1」「2」「中研院…」「中研院…」），依序配對。
- AO11（p.134）等少數頁的上標在 PDF 中就沒有文字（只剩「、、」），作者沒有單位編號。

編號中的數字對到「報告者」「通訊作者」行時，不算單位（affil 去掉並重新編號），
而是用來標 presenter；一覽表的報告者姓名優先。STAR = "presenter"。

另外輸出 SourceRecord 沒定義的鍵：day（"2023-01-16"）、time（"10:30-12:30"，口頭是場次時段，
不是個別演講時間；工作坊與演講是個別時間）、room（"人文大樓H104教室"、"茂榜廳"、"海報區A"）、
competition（True／False／None）。

壁報區：依 p.8 壁報張貼地圖，AP/BP/CP 在海報區A、EP 在海報區B、DP/FP/GP 在海報區D；
但 p.52–55 壁報場次表把 CP 標成「海報區C」，兩者不一致，這裡依地圖。
"""

from __future__ import annotations

import re

from . import common as C
from .. import normalize as N

YEAR = 2023
ABSTRACT_LEVEL = "digital"
STAR = "presenter"
MATCH_BY_CODE = True

PDF = "2023CABE大會手冊.pdf"

GROUP = {
    "A": "動物行為", "B": "聯合國永續發展目標(SDGs)", "C": "族群與群聚生態學", "D": "生理生態學",
    "E": "系統分類、族群遺傳與演化", "F": "古生物學", "G": "跨學科研究主題",
}
D1, D2 = "2023-01-16", "2023-01-17"
ROOM = "人文大樓{}教室"
# (平行場次, 日期, 時段, 教室, 組別字母, 起, 迄, 競賽)
ORAL_SLOTS = [
    (1, D1, "10:30-12:30", "H104", "C", 1, 5, True),
    (1, D1, "10:30-12:30", "H106", "D", 1, 5, True),
    (1, D1, "10:30-12:30", "H204", "A", 5, 10, True),
    (1, D1, "10:30-12:30", "H205", "E", 1, 4, True),
    (1, D1, "10:30-12:30", "H206", "F", 1, 5, True),
    (1, D1, "10:30-12:30", "H207", "A", 1, 4, True),
    (1, D1, "10:30-12:30", "H208", "C", 6, 11, True),
    (2, D1, "13:30-15:30", "H104", "C", 20, 27, True),
    (2, D1, "13:30-15:30", "H204", "A", 11, 18, True),
    (2, D1, "13:30-15:30", "H205", "E", 5, 12, True),
    (2, D1, "13:30-15:30", "H206", "B", 1, 8, True),
    (2, D1, "13:30-15:30", "H207", "G", 1, 8, True),
    (2, D1, "13:30-15:30", "H208", "C", 12, 19, True),
    (3, D1, "16:00-17:30", "H104", "C", 28, 32, False),
    (3, D1, "16:00-17:30", "H106", "D", 6, 9, True),
    (3, D1, "16:00-17:30", "H204", "A", 19, 22, True),
    (3, D1, "16:00-17:30", "H205", "E", 13, 16, True),
    (3, D1, "16:00-17:30", "H206", "C", 33, 36, False),
    (3, D1, "16:00-17:30", "H208", "B", 9, 12, False),
    (4, D2, "9:00-10:00", "H104", "C", 41, 44, False),
    (4, D2, "9:00-10:00", "H106", "D", 10, 13, False),
    (4, D2, "9:00-10:00", "H205", "E", 17, 20, False),
    (4, D2, "9:00-10:00", "H206", "C", 37, 40, False),
    (4, D2, "9:00-10:00", "H207", "G", 9, 12, False),
    (4, D2, "9:00-10:00", "H208", "A", 23, 26, False),
    (5, D2, "10:30-12:30", "H104", "C", 45, 50, False),
    (5, D2, "10:30-12:30", "H204", "A", 27, 31, False),
    (5, D2, "10:30-12:30", "H205", "E", 21, 24, False),
    (5, D2, "10:30-12:30", "H206", "C", 51, 55, False),
    (5, D2, "10:30-12:30", "H207", "G", 13, 17, False),
    (5, D2, "10:30-12:30", "H208", "B", 13, 16, False),
]
POSTER_AREA = {"A": "海報區A", "B": "海報區A", "C": "海報區A", "E": "海報區B", "D": "海報區D", "F": "海報區D", "G": "海報區D"}

# 演講（p.9 一覽表、議程）：講者 → (session, 日期, 時間)
KEYNOTE = {
    "焦傳金": ("開幕演講", D1, "9:20-10:10"),
    "關永才": ("動行主題演講", D1, "10:30-12:30"), "黃文山": ("動行主題演講", D1, "10:30-12:30"),
    "卓逸民": ("動行主題演講", D1, "13:30-15:30"), "李後鋒": ("動行主題演講", D1, "13:30-15:30"),
    "李玲玲": ("永續主題演講", D2, "9:00-10:00"),
    "盧倩儀": ("永續主題演講", D2, "10:30-12:30"), "張世杰": ("永續主題演講", D2, "10:30-12:30"),
    "陳昭倫": ("閉幕演講(一)", D2, "13:20-14:30"), "林登秋": ("閉幕演講(二)", D2, "15:00-16:00"),
}
# 工作坊（p.12、14、15 一覽表，依摘要頁順序）：(教室, 日期, [各篇時間])
WORKSHOP = {
    "陸域保育工作坊": ("人文大樓H103教室", D1, ["10:30-11:00", "11:00-11:30", "11:30-12:00", "12:00-12:30",
                                          "13:30-14:00", "14:00-14:30", "14:30-15:00", "15:00-15:30",
                                          "16:00-17:30"]),
    "風場水下噪音與鯨豚工作坊": ("人文大樓H207教室", D1, ["16:00-16:15", "16:15-16:30", "16:30-16:45", "16:45-17:00"]),
    # 第一篇（溫國彰，工作坊引言）不在一覽表，時間取工作坊開始 9:00-9:10
    "海洋保育工作坊": ("人文大樓H103教室", D2, ["9:00-9:10", "9:10-9:25", "9:25-9:40", "9:40-9:55", "10:20-10:35",
                                       "10:35-10:50", "10:50-11:05", "11:05-11:20", "11:20-11:35", "11:35-11:50"]),
}

_CODE_LINE = re.compile(r"^\s*(?:平行場次\s*(\d)\s*_\s*|壁報\s*_\s*)([A-G])([OP])(\d{2})\s*$")
_SPECIAL_LINE = re.compile(r"^\s*(開幕演講|主題演講|閉幕演講\s*[(（][一二][)）]|陸域保育工作坊|風場水下噪音與鯨豚工作坊|海洋保育工作坊)\s*$")
_ABS_HEAD = re.compile(r"^\s*(摘\s*要|Abstract|ABSTRACT|abstract|Summary)\s*[:：]?\s*$")
_KW = re.compile(r"^\s*[【\[(（]?\s*(關鍵字詞|關鍵字|關鍵詞|key\s*-?\s*words?)\s*[】\])）]?\s*[:：]?", re.I)
_FOOT = re.compile(r"^\s*\d+\s*/\s*466\s*$")
_RUNHEAD = "大會手冊－摘要集"
_CANCEL = re.compile(r"^\s*[(（]?\s*因故取消\s*[)）]?\s*$")
_MARKLINE = re.compile(r"^[\d\s,，.*＊#]+$")
_NUMBERED = re.compile(r"^\s*(\d{1,2})(?:\s*[.．、]\s*|\s+)(?=[^\d\s,，])")
_ROLE_P = re.compile(r"(?i)報告者|報告人|講者|speaker|present|reporter|主持人")
_ROLE_C = re.compile(r"(?i)通訊作者|corresponding")
_PII = re.compile(r"(?i)報告者|報告人|通訊作者|聯絡人|主持人|speaker\s*[:：]|presenting|presenter|reporter|"
                  r"corresponding|e-?mail|tel[:：.]|電話|地址")
_INST = re.compile(r"大學|學院|研究所|學系|系$|研究院|中心|博物館|試驗所|管理處|動物園|協會|學會|基金會|公司|署|局|"
                   r"學程|海洋世界|Congratulafin|研究室|實驗室|政府|醫院|國小|國中|高中|中學|"
                   r"(?i:\b(?:department|universit|institut|college|school|museum|academia|center|centre|council|zoo\b|"
                   r"laborator|program|ministry|bureau|agency|foundation|society|herbarium|station))")
# 演講者職稱（單位行尾）
_JOBTITLE = re.compile(r"\s*(特聘教授|副教授|助理教授|教授|副館長|館長|研究員|副研究員|助研究員|博士候選人|"
                       r"專案工程師|助理研究員|碩士生|博士生)\s*$")


# ---------- 議程與一覽表 ----------

def _slot_of(letter: str, num: int):
    for par, day, time, room, lt, a, b, comp in ORAL_SLOTS:
        if lt == letter and a <= num <= b:
            return par, day, time, ROOM.format(room), comp
    return None


# 工作坊一覽表的講者（依摘要頁順序）
WORKSHOP_SPEAKER = {
    "陸域保育工作坊": ["吳立偉", "劉建男", "陳湘繁", "翁國精", "楊懿如", "陳子英", "林宣佑", "方韻如", "鄭明倫"],
    "風場水下噪音與鯨豚工作坊": ["蔡孟汎", "翁仕賢", "楊瑋誠", "李沛沂"],
    "海洋保育工作坊": ["溫國彰", "陳瑩", "郭庭君", "蘇珊慧", "翁進興", "李政璋", "馮加伶", "姚秋如", "陳昭倫", "郭庭羽"],
}


# 摘要頁題目的字在 PDF 中就缺漏，依一覽表補回
TITLE_FIX = {"AO10": "兩年後還記得嗎？斑龜的長期記憶能力測試"}


def _roster(pages: list[str]) -> tuple[dict, set]:
    """一覽表（layout 模式）：編號 → 報告者姓名；以及「因故取消」的編號。"""
    names, cancelled = {}, set()
    for p in list(range(16, 23)) + list(range(37, 46)):
        lines = pages[p].split("\n")
        for i, ln in enumerate(lines):
            m = re.match(r"^\s*([A-G][OP]\d{2})\b\s*(.*)$", ln)
            if not m:
                continue
            code, rest = m.group(1), m.group(2)
            if not rest.strip() and i + 1 < len(lines) and "因故取消" in lines[i + 1]:
                cancelled.add(code)
                rest = lines[i + 1].replace("因故取消", "")
            nm = re.match(rf"^\s*([{C.CJK}]{{2,5}})(?:\s{{2,}}|$)", rest)
            if nm:
                names[code] = nm.group(1)
    return names, cancelled


# ---------- 文字 ----------

def _join(lines) -> str:
    out = []
    for ln in lines:
        s = ln.strip()
        if out and s and re.search(r"[^\W\d_]-$", out[-1]) and not N.has_cjk(out[-1][-2:]):
            out[-1] = out[-1] + s
        else:
            out.append(s)
    return C.join_lines(out)


_FWP = "，。、；：！？（）「」『』"


def _tight(t: str) -> str:
    t = re.sub(f"(?<=[{C.CJK}{_FWP}])[ \t]+(?=[{_FWP}])", "", t)
    t = re.sub(f"(?<=[{_FWP}])[ \t]+(?=[{C.CJK}{_FWP}A-Za-z])", "", t)
    # 排版撐開的字距：「植 物 相 ， 湖 中」
    t = re.sub(f"(?<=[{C.CJK}{_FWP}]) (?=[{C.CJK}{_FWP}])", "", t)
    return t


def _split_title(lines: list[str]):
    lines = [l.strip() for l in lines if l.strip()]
    zh, en = [], []
    if lines and not N.has_cjk(lines[0]) and any(N.has_cjk(l) for l in lines):
        k = next(i for i, l in enumerate(lines) if N.has_cjk(l))
        en, zh = lines[:k], lines[k:]
    else:
        for s in lines:
            if zh and not en and not N.has_cjk(s) and re.match(r"[A-Z0-9(（]", s) \
                    and len(re.findall(r"[A-Za-z]{2,}", s)) >= 3 and N.has_cjk(" ".join(zh)) \
                    and not re.search(r"[(（][^)）]*$", zh[-1]):
                en.append(s)
            elif en:
                en.append(s)
            else:
                zh.append(s)
    title = _join(zh).replace("\n", " ") if zh else None
    title_en = _join(en).replace("\n", " ") if en else None
    if title_en:
        # 「(Interrupting landing behavior …)」：整個英文題目包在括號裡
        title_en = re.sub(r"^\s*[(（]\s*(.*?)\s*[)）]\s*$", r"\1", title_en)
    if title:
        title = re.sub(r"^\s*[(（]\s*(.*?)\s*[)）]\s*$", r"\1", title) if not N.has_cjk(title) else title
    if not title:
        title, title_en = title_en, None
    te = C.clean_text(title_en, tai=False) if title_en else None
    if te:
        # 「Cats（Prionailurus bengalensis）at」→ 半形括號前後補空白
        te = re.sub(r"(?<=[A-Za-z])\(", " (", re.sub(r"\)(?=[A-Za-z])", ") ", te))
    return (C.clean_title(title) if title else None), te


# ---------- 作者 ----------

_AUTH = re.compile(r"[A-Za-z" + C.CJK + r".\-)]\s?\d{1,2}(?:\s*[,，]\s*\d{1,2})*\s*[*＊#]?\s*(?:[，,、;；&]|\band\b|$|\s+[A-Z" + C.CJK + "])")
# 「梁庭瑄 Liang Ting-Hsuan」：中文名後接英文名
_SPACE_NAME = re.compile(r"^([" + C.CJK + r"]{2,5})\s+([A-Za-z][A-Za-z .\-']+)$()()")
_PAREN_NAME = re.compile(r"^([" + C.CJK + r"]{2,5})\s*[(（]([A-Za-z .,\-']+)[)）]$|^([A-Za-z .,\-']+?)\s*[(（]([" + C.CJK + r"]{2,5})[)）]$")


def _star_after(s: str) -> str:
    """「Hsiao-Hui Huang*1,7」：星號在上標前 → 移到上標後。"""
    return re.sub(r"([*＊])(\d{1,2}(?:\s*,\s*\d{1,2})*)", r"\2\1", s)


_NAMELIST = re.compile(rf"^[、，,\s]*(?:[{C.CJK}]{{2,4}}(?:\s*[、，,]+\s*[{C.CJK}]{{2,4}})+[、，,\s]*|[、，,\s]+)$")


def _is_author_line(s: str) -> bool:
    s = _star_after(s.strip())
    if not s or _MARKLINE.match(s):
        return False
    hits = _AUTH.findall(s)
    if not hits:
        return False
    return bool(re.search(r"\d\s*[*＊#]?$|[*＊#]$", s)) or len(hits) >= 2


def _authors(txt: str):
    s = N.fold_compat(txt)
    s = re.sub(r"[(（][^)）]*[)）]", lambda m: m.group(0).replace(",", " ").replace("，", " "), s)
    # 「呂沛昕 1、2」：上標以頓號分隔
    s = re.sub(r"(?<=\d)\s*、\s*(?=\d)", ",", s)
    s = _star_after(s)
    # 「GAO, Yue-Yin1, 3」：姓氏大寫在前
    s = re.sub(r"\b([A-Z]{2,}),\s*([A-Z][a-z]+(?:-[A-Za-z]+)?)", r"\2 \1", s)
    # 「Chun-Kai, YANG」：只有一位作者、姓名中間有逗號
    s = re.sub(r"^\s*([A-Z][a-z]+-[A-Za-z]+),\s*([A-Z][A-Za-z]+)\s*$", r"\1 \2", s)
    # 「吳政翰 Cheng-Han , Wu1」：中英並列時英文名中的逗號
    if N.has_cjk(s):
        s = re.sub(r"(?<=[A-Za-z])\s*,\s*(?=[A-Z][a-z]+\s*\d)", " ", s)
    # 「Chi-Heng, Hsieh (謝季恆)」：英文名中的逗號
    s = re.sub(r"([A-Za-z\-]+),\s*([A-Za-z\-]+\s*[(（][" + C.CJK + r"])", r"\1 \2", s)
    # 英文作者之間只有空白：「Du-Yang Tsai1,2 An Tzu Hsiao1,3」
    s = re.sub(r"(?<=[A-Za-z])(\s?\d{1,2}(?:\s*,\s*\d{1,2})*\s*[*＊#]?)\s+(?=[A-Z])", r"\1, ", s)
    # 「張明雄 1 2」：上標之間漏了逗號
    s = re.sub(r"(?<=\d) (?=\d)", ",", s)
    s = re.sub(r"[，、]\s*\d{1,2}\*?\s*(?=[，、])", "", s)
    authors = C.split_authors(s)
    zh, en = [], []
    for a in authors:
        m = _PAREN_NAME.match(a["name"].strip()) or _SPACE_NAME.match(a["name"].strip())
        if m:
            zh.append({**a, "name": m.group(1) or m.group(4)})
            en.append({**a, "name": re.sub(r"\s+", " ", (m.group(2) or m.group(3)).strip())})
        else:
            zh.append(a)
    if en and len(en) != len(zh):
        en = []
    return zh, en


# ---------- 單位 ----------

_EN_ADDR = re.compile(r"(?i)\b(no\.|road|rd\.?|st\.|street|sec\.|section|lane|ln\.|alley|dist\.)(?=\s|$)|^\d[\d\-\s]*$")


def _clean_affil(v: str) -> str:
    v = C.strip_pii(v)
    m = re.search(r"(?i)[;；,，。]?\s*(報告者|通訊作者|聯絡人|主持人|correspond|presen|reporter|speaker|e-?mail).*$", v)
    if m:
        v = v[:m.start()]
    v = _JOBTITLE.sub("", v)
    if N.has_cjk(v):
        # 中文地址段（「…，台北市…路…號」）
        parts = re.split(r"[，,]", v)
        keep = []
        for p in parts:
            if re.search(r"[\d一二三四五六七八九十]+\s*號|[路街]\s*\S{0,3}段|[路街巷]\s*\d", p):
                break
            keep.append(p)
        v = "，".join(k.strip() for k in keep if k.strip()) if len(parts) > 1 else v
    else:
        parts = [x.strip() for x in v.split(",")]
        parts = [re.sub(r"\s*\d{3}-\d{4}\b|(?<=[A-Za-z])\s*\d{3,6}\b", "", x).strip() for x in parts
                 if not _EN_ADDR.search(x)]
        v = ", ".join(x for x in parts if x)
    v = re.sub(r"\s+\d{3,6}(?=\s*[,，]|\s*$)", "", v)
    return C.clean_text(v.strip(" ,，。.;；:：/"))


_EN_START = re.compile(r"(?i)^(dept|department|institute|school|college|cent(er|re)|faculty|graduate|laborator|"
                       r"museum|division|program|research|national|university|academia|biodiversity|endemic|"
                       r"international|taiwan|bureau|ministry|council|society|foundation|higher)")


def _head_block(lines: list[str]):
    """單位區塊 → (單位 {鍵: [文字]}, 角色 {鍵: "p"/"c"/"pc"}, 剩下的孤立上標行)。

    有編號的單位以編號為鍵；沒有編號的單位用 ("u", n) 當鍵，避免與「1. 報告者」之類的角色編號相撞。"""
    items: dict = {}
    numbered: set = set()
    roles: dict = {}
    queue: list[list] = []
    last = None   # 上一個單位鍵（續行接回）
    pii_tail = False
    nu = 0
    # 一行內有多個編號單位（「…協會; 2 中央研究院…」）
    split = []
    for raw in lines:
        split += re.split(r"\s*[;；]\s*(?=\d{1,2}\s*[.．、]?\s*[" + C.CJK + r"A-Z])", raw)
    for raw in split:
        s = N.fold_compat(raw).strip()
        if not s:
            continue
        if _MARKLINE.match(s):
            queue.append([int(x) for x in re.findall(r"\d+", s)] or ["*"])
            continue
        if queue and len(queue[0]) == 1 and isinstance(queue[0][0], int) and queue[0][0] in items \
                and not _PII.search(s):
            # 同一編號再出現一次：中英文並列的同一單位（AP01「1 國立中山大學…」「1 Department of …」），只留第一個
            queue.pop(0)
            last = None
            pii_tail = True
            continue
        m = _NUMBERED.match(s)
        sym = re.match(r"^\s*([*＊#])\s*", s)
        if m:
            k, txt = int(m.group(1)), s[m.end():]
        elif sym:
            k, txt = "*", s[sym.end():]
        elif queue and len(queue[0]) == 1 and (queue[0][0] == "*" or queue[0][0] not in items) \
                and not (_PII.search(s) and not _ROLE_P.search(s) and not _ROLE_C.search(s)
                         and not _INST.search(_clean_affil(s) or "")):
            k, txt = queue.pop(0)[0], s
        else:
            k, txt = None, s
        if _PII.search(txt) or C.is_pii_line(txt):
            pre = _clean_affil(txt)
            role = None
            if _ROLE_P.search(txt):
                role = "pc" if _ROLE_C.search(txt) else "p"
            elif _ROLE_C.search(txt):
                role = "c"
            if pre and k is None and last is not None and (len(pre) < 6 or not _INST.search(pre)):
                # 單位折行後接聯絡資訊（「…地理環境資源學」「系通訊作者：…」）
                items[last].append(pre)
            elif pre and _INST.search(pre):
                # 同一行前半是單位（「人禾環境倫理發展基金會；報告者&通訊作者：…」）
                if isinstance(k, int):
                    kk = k
                    numbered.add(k)
                else:
                    nu += 1
                    kk = ("u", nu)
                items.setdefault(kk, []).append(pre)
                if role and "p" in role:
                    roles.setdefault(("pres", kk), role)
            elif role:
                roles[k if k is not None else "?"] = role
            pii_tail = True
            last = None
            continue
        if k == "*":
            # 「*國立中山大學生物科學系」：星號標的單位（名字旁有 * 的作者都屬於它）
            nu += 1
            k = ("s", nu)
        if k is None:
            if pii_tail:
                continue   # email／地址之後的續行
            new_en = (not N.has_cjk(s) and _EN_START.match(s) and last is not None
                      and re.search(r"(Taiwan|China|Japan|USA|\.)\s*$", items[last][-1]))
            if last is not None and not new_en and (last in numbered or not _INST.search(s)
                                                    or (not N.has_cjk(s) and not _EN_START.match(s))):
                items[last].append(s)
                continue
            nu += 1
            k = ("u", nu)
        else:
            numbered.add(k)
        items.setdefault(k, []).append(txt)
        last = k
        pii_tail = False
    # 編號排在單位文字之後（「國立臺灣師範大學生命科學系」…「1.」）：剩下的單一編號依序配給沒有編號的單位
    unk = [k for k in items if not isinstance(k, int)]
    singles = [q for q in queue if len(q) == 1 and isinstance(q[0], int) and q[0] not in items and q[0] not in roles]
    if unk and singles and len(singles) == len(unk) and len(singles) == len(queue):
        for k, q in zip(unk, singles):
            items[q[0]] = items.pop(k)
        queue = []
    return items, roles, queue


def _split_marks(marks: list, keys: set) -> list:
    """「劉璟儀 13」：上標之間漏了逗號（13 → 1, 3）。"""
    if not keys:
        return marks
    mx = max(keys)
    out = []
    for x in marks:
        if isinstance(x, int) and x > mx and x >= 10 and all(1 <= int(d) <= mx for d in str(x)):
            out += [int(d) for d in str(x)]
        else:
            out.append(x)
    return out


def _assign_affils(authors, items, roles, queue):
    """作者上標 → 單位清單（去掉角色編號後重新編號），並標 presenter。"""
    empty = [a for a in authors if not a["affil"]]
    if queue and empty and len(queue) == len(empty):
        for a, q in zip(empty, queue):
            a["affil"] = [x for x in q if isinstance(x, int)]
            if "*" in q:
                a["presenter"] = True
    num_keys = {k for k in items if isinstance(k, int)}
    role_keys = {k for k in roles if isinstance(k, int) and k not in items}
    all_num = num_keys | role_keys
    for a in authors:
        a["affil"] = _split_marks(a["affil"], all_num)
    used = {x for a in authors for x in a["affil"]}
    # 單位編號整體錯位（作者標 1–3、單位寫成 4–6）
    if all_num and used and not (used & all_num) and min(all_num) > 1:
        sh = min(all_num) - 1
        items = {(k - sh if isinstance(k, int) else k): v for k, v in items.items()}
        roles = {(k - sh if isinstance(k, int) else k): v for k, v in roles.items()}
        num_keys = {k for k in items if isinstance(k, int)}
        role_keys = {k for k in roles if isinstance(k, int) and k not in items}
    real = sorted(num_keys) + sorted((k for k in items if not isinstance(k, int)), key=lambda k: k[1])
    renum = {k: i + 1 for i, k in enumerate(real)}
    affiliations = []
    for k in real:
        txt = " ".join(items[k]) if not N.has_cjk("".join(items[k])) else "".join(items[k])
        affiliations.append(_clean_affil(txt))
    star_aff = [renum[k] for k in real if not isinstance(k, int) and k[0] == "s"]
    if star_aff:
        for a in authors:
            if a["presenter"]:
                a["affil"] = a["affil"] + [("star", x) for x in star_aff]
    pkeys = {k for k, r in roles.items() if "p" in r and isinstance(k, int)}
    star_is_c = roles.get("*") == "c"
    any_role = any(k != "?" for k in roles)
    for a in authors:
        marks = a["affil"]
        marks = [x for x in marks if not isinstance(x, tuple)] + [x for x in marks if isinstance(x, tuple)]
        pres = any(x in pkeys for x in marks)
        if not pkeys and a["presenter"] and not star_is_c:
            pres = True
        if not any_role and not pkeys and a["presenter"]:
            pres = True
        a["presenter"] = pres
        a["affil"] = [renum[x] for x in marks if x in renum] + [x[1] for x in marks if isinstance(x, tuple)]
    if len(affiliations) == 1 and authors and not any(a["affil"] for a in authors):
        for a in authors:
            a["affil"] = [1]
    if any(not v for v in affiliations):
        keep = [i for i, v in enumerate(affiliations) if v]
        mp = {i + 1: j + 1 for j, i in enumerate(keep)}
        affiliations = [affiliations[i] for i in keep]
        for a in authors:
            a["affil"] = [mp[x] for x in a["affil"] if x in mp]
    return affiliations


# ---------- 內文 ----------

def _body(lines: list[str]):
    body, kws, cur = [], [], None
    for ln in lines:
        s = ln.strip().replace("︰", "：")
        if not s:
            continue
        if _KW.match(s):
            cur = [s]
            kws.append(cur)
            continue
        if cur is not None:
            cur.append(s)
            continue
        if re.fullmatch(r"\d(\s+\d)*", s):
            continue   # 上標（km²）被排到內文最後的孤立數字行
        body.append(s)
    while body and (C.is_pii_line(body[-1]) or _PII.match(body[-1])):
        body.pop()
    abstract_en = None
    k = len(body)
    while k > 0 and not N.has_cjk(body[k - 1]):
        k -= 1
    if 0 < k < len(body) and len(" ".join(body[k:])) > 200:
        # 中文摘要後接整段英文摘要（AP23）
        body, en = body[:k], body[k:]
        abstract_en = C.clean_abstract(_join(en))
    abstract = C.clean_abstract(_tight(_join(body))) if body else None
    kz, ke = [], []
    for k in kws:
        txt = _join(k).replace("\n", " ")
        vals = C.split_keywords(txt)
        if re.match(r"\s*[【\[(（]?\s*key", txt, re.I):
            ke += vals
        else:
            kz += vals
    if abstract and not N.has_cjk(abstract) and ke and not kz:
        kz, ke = ke, []
    return abstract, abstract_en, kz, ke


def _body_start(lines: list[str], start: int) -> int:
    """沒有「摘要」標題：第一個長的內文行（中文約 30 字以上或英文 70 字元以上，且不是單位／聯絡資訊）。"""
    for i in range(start, len(lines)):
        s = lines[i].strip()
        w = sum(2 if N.has_cjk(ch) else 1 for ch in s)
        if w >= 56 and not _NUMBERED.match(s) and not _PII.search(s) and not _is_author_line(s) \
                and not (_INST.search(s) and not re.search(r"[，。；]", s)):
            return i
    return len(lines)


def _parse_page(lines: list[str]):
    """一頁 → (標題區行, 作者行, 單位區行, 內文行, 取消)。lines 已去掉頁首、編號行、頁碼。"""
    cancelled = False
    if lines and _CANCEL.match(lines[0]):
        cancelled = True
        lines = lines[1:]
    ai = next((i for i, l in enumerate(lines) if _ABS_HEAD.match(l)), None)
    if ai is None:
        bi = _body_start(lines, 2)
        head, rest = lines[:bi], lines[bi:]
    else:
        head, rest = lines[:ai], lines[ai + 1:]
    head = [l for l in head if l.strip()]
    pre_marks = []
    cands = [i for i, l in enumerate(head) if i > 0 and _is_author_line(l)]
    strong = [i for i in cands if len(_AUTH.findall(head[i])) >= 2 or re.search(r"[*＊#]\s*$", head[i])]
    au = strong[0] if strong else (cands[0] if cands else None)

    def affil_start(s):
        s = s.strip()
        return bool(_NUMBERED.match(s) or _MARKLINE.match(s) or _PII.search(s) or C.is_pii_line(s)
                    or (_INST.search(s) and not _AUTH.search(s) and not re.search(r"[、,，]", s.split(" ")[0])))

    if au is None:
        fi = next((i for i, l in enumerate(head) if i > 0 and affil_start(l) and not _MARKLINE.match(l.strip())),
                  len(head))
        au = max(fi - 1, 1) if len(head) > 1 else 0
        # 作者行前面若是「、、」之類的殘字行，略過
        while au > 1 and not re.search(f"[{C.CJK}A-Za-z]", head[au]):
            au -= 1
        # 作者折成多行（「許巧萱 、張佳瑛」「、、」「、吳幸如 、陳俊霖」）
        while au > 1 and _NAMELIST.match(head[au - 1].strip()):
            au -= 1
    fi = next((i for i in range(au + 1, len(head)) if affil_start(head[i])
               and not (_MARKLINE.match(head[i].strip()) and i + 1 < len(head)
                        and re.match(r"\s*[、，,]", head[i + 1]))), len(head))
    title_lines = []
    for l in head[:au]:
        if _MARKLINE.match(l.strip()):
            pre_marks.append(l)
        elif re.search(f"[{C.CJK}A-Za-z]", l):
            title_lines.append(l)
    auth_lines = [l for l in head[au:fi] if re.search(f"[{C.CJK}A-Za-z]", l) or _MARKLINE.match(l.strip())]
    # 題目與作者之間的孤立上標（「2.」「1」）多半屬於後面的單位或聯絡行，放到單位區最後再配對
    return title_lines, auth_lines, head[fi:] + pre_marks, rest, cancelled


def _record(lines, *, page, code=None, kind=None, session=None, presenter_name=None):
    title_lines, auth_lines, affil_lines, rest, cancelled = _parse_page(lines)
    title, title_en = _split_title(title_lines)
    auth_txt = _join(auth_lines).replace("\n", " ")
    auth_txt = re.sub(r"^[、,，\s]+|[、,，\s]+$", "", auth_txt)
    authors, authors_en = _authors(auth_txt) if auth_txt else ([], [])
    items, roles, queue = _head_block(affil_lines)
    affiliations = _assign_affils(authors, items, roles, queue)
    if presenter_name:
        key = lambda n: N.name_key(n.replace("啓", "啟"))
        hit = [a for a in authors if key(a["name"]) == key(presenter_name)]
        if hit:
            for a in authors:
                a["presenter"] = a in hit
    if authors_en and len(authors_en) == len(authors):
        for a, e in zip(authors, authors_en):
            e["affil"], e["presenter"] = a["affil"], a["presenter"]
    abstract, abstract_en, kz, ke = _body(rest)
    flags = ["cancelled_in_source"] if cancelled else []
    return C.record(code=code, type=kind, session=session, title=title, title_en=title_en, authors=authors,
                    authors_en=authors_en, affiliations=affiliations, abstract=abstract, abstract_en=abstract_en, keywords=kz,
                    keywords_en=ke, file=PDF, page=page, flags=flags)


def _page_lines(txt: str) -> list[str]:
    lines = [l for l in txt.split("\n")]
    lines = [l for l in lines if l.strip() and _RUNHEAD not in l and not _FOOT.match(l)]
    return lines


def extract(cfg) -> list[dict]:
    path = C.raw_web(cfg) / "2023" / PDF
    pages = C.pdf_pages(path)
    lay = C.pdf_pages(path, layout=True)
    roster, cancelled = _roster(lay)
    out = []
    ws_seen: dict[str, int] = {}
    for pno, txt in enumerate(pages, 1):
        if pno < 59 or pno > 458:
            continue
        lines = _page_lines(txt)
        if not lines:
            continue
        if "Congratulafin" in lines:
            # p.90：單位「Congratulafin 鯊魚公民回報創辦人」被拆到講者姓名前後
            i = lines.index("Congratulafin")
            lines = lines[:i] + [lines[i + 1], "Congratulafin 鯊魚公民回報創辦人"] + lines[i + 3:]
        m = _CODE_LINE.match(lines[0])
        if m:
            par, letter, op, num = m.group(1), m.group(2), m.group(3), int(m.group(4))
            code = f"{letter}{op}{num:02d}"
            kind = "oral" if op == "O" else "poster"
            rec = _record(lines[1:], page=pno, code=code, kind=kind, session=GROUP[letter],
                          presenter_name=roster.get(code))
            if kind == "oral":
                slot = _slot_of(letter, num)
                par_, day, time, room, comp = slot
                if par and int(par) != par_:
                    rec["flags"].append("schedule_mismatch")
                rec.update(day=day, time=time, room=room, competition=comp)
            else:
                rec.update(day=None, time=None, room=POSTER_AREA[letter], competition=None)
            if code in TITLE_FIX:
                rec["title"] = C.clean_title(TITLE_FIX[code])
            if code in cancelled and "cancelled_in_source" not in rec["flags"]:
                rec["flags"].append("cancelled_in_source")
            out.append(rec)
            continue
        m = _SPECIAL_LINE.match(lines[0])
        if not m:
            continue
        label = re.sub(r"\s+", "", m.group(1))
        if label in WORKSHOP:
            room, day, times = WORKSHOP[label]
            k = ws_seen.get(label, 0)
            ws_seen[label] = k + 1
            spk = WORKSHOP_SPEAKER[label]
            rec = _record(lines[1:], page=pno, kind="oral", session=label,
                          presenter_name=spk[k] if k < len(spk) else None)
            rec.update(day=day, time=times[k] if k < len(times) else None, room=room, competition=False)
        else:
            rec = _record(lines[1:], page=pno, kind="keynote", session=label)
            name = rec["authors"][0]["name"] if rec["authors"] else None
            sess, day, time = KEYNOTE.get(name, (label, None, None))
            for a in rec["authors"]:
                a["presenter"] = True
            rec.update(session=sess, day=day, time=time, room="茂榜廳", competition=False)
        out.append(rec)
    return out
