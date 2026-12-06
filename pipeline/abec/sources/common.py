"""各年 parser 共用工具：讀檔、接回硬換行、作者與單位解析、去除個資。"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .. import config
from .. import normalize as N

CJK = N.CJK


# ---------- 路徑 ----------

def raw_main(cfg) -> Path:
    return config.path(cfg["sources"]["raw_main"])


def raw_extra(cfg) -> Path:
    return config.path(cfg["sources"]["raw_extra"])


def raw_web(cfg) -> Path:
    """2019–2024 從網路下載的資料（網路資料/<年>/）"""
    return config.path(cfg["sources"]["web"])


def raw_old_laptop(cfg) -> Path:
    """舊筆電找到的補充資料"""
    return config.path(cfg["sources"]["old_laptop"])


def raw_supplement(cfg) -> Path:
    """2026 年之後陸續補到的資料（檔名以年份開頭，如 2020 大會手冊）"""
    return config.path(cfg["sources"]["supplement"])


def y2026(cfg) -> Path:
    return config.path(cfg["sources"]["y2026"])


# ---------- 讀檔 ----------

def pdf_pages(path: Path, layout: bool = False) -> list[str]:
    """用 pdftotext 逐頁取文字（回傳 list，index 0 = 第 1 頁）。"""
    args = ["pdftotext", "-enc", "UTF-8"]
    if layout:
        args.append("-layout")
    out = subprocess.run([*args, str(path), "-"], capture_output=True, check=True).stdout
    pages = out.decode("utf-8", "replace").split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    return pages


def docx_paragraphs(path: Path) -> list[str]:
    """Word 段落（含表格內文字，依文件順序）。"""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(str(path))
    out = []
    for el in d.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            out.append(Paragraph(el, d).text)
        elif tag == "tbl":
            for row in Table(el, d).rows:
                seen = set()
                for cell in row.cells:
                    if id(cell._tc) in seen:
                        continue
                    seen.add(id(cell._tc))
                    out.append(cell.text)
    return out


# ---------- 文字 ----------

_HYPHEN_END = re.compile(r"[A-Za-z]-$")


def join_lines(lines) -> str:
    """把 PDF 的硬換行接回段落：中文與中文之間直接相連，英文之間補空白，
    行尾連字號保留並直接相連。空行視為段落分隔（以換行保留）。"""
    paras, cur = [], ""
    for ln in lines:
        s = ln.strip()
        if not s:
            if cur:
                paras.append(cur)
                cur = ""
            continue
        if not cur:
            cur = s
        elif _HYPHEN_END.search(cur):
            # Word 轉出的 PDF 不會自動斷字，行尾連字號多半是複合字的一部分（Non-reefal、Ying-Yung）
            cur += s
        elif re.search(f"[{CJK}，。、；：！？（）「」]$", cur) or re.match(f"[{CJK}，。、；：！？（）「」]", s):
            cur += s
        else:
            cur += " " + s
    if cur:
        paras.append(cur)
    return "\n".join(paras)


def clean_text(s, *, tai=False) -> str:
    """一般欄位（題目、單位）的正規化。"""
    v, _ = N.text(s, tai=tai)
    return v


def clean_title(s) -> str:
    v, _, _ = N.title(s)
    return v


_SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"


def clean_abstract(s) -> str | None:
    """摘要：相容漢字、異體字、空白；保留段落換行，不動標點（避免改到內文數值）。"""
    if not s:
        return None
    s = N.fold_compat(str(s)).translate(N.VARIANTS)
    s = strip_pii(s)
    paras = []
    for p in s.split("\n"):
        p = N.clean_space(p)
        p = re.sub(r"\s*([，。、；：！？「」』『])\s*", r"\1", p)
        p = re.sub(r"（\s+", "（", re.sub(r"\s+）", "）", p))
        if p:
            paras.append(p)
    out = "\n".join(paras).strip()
    return out or None


# ---------- 個資 ----------

EMAIL = re.compile(r"[\w.+\-]+\s*@\s*[\w\-]+(?:\.[\w\-]+)+")
PHONE = re.compile(r"(?:\+?886[\s\-]?|\(0\d\)|0\d[\s\-])\d{1,4}[\s\-]?\d{3,4}[\s\-]?\d{3,4}")
PII_LINE = re.compile(r"(?i)^\W*(?:e-?mail|通訊作者|聯絡人|corresponding\s+author|電話|tel|fax|傳真|地址|address)\s*[:：.]"
                      r"|通訊作者|corresponding author")


def strip_pii(s: str) -> str:
    s = EMAIL.sub("", s)
    s = PHONE.sub("", s)
    return s


def is_pii_line(s: str) -> bool:
    """整行都是聯絡資訊（email、「通訊作者：…」「Tel: …」）。一般內文提到 address 不算。"""
    return bool(EMAIL.search(s) or (PII_LINE.search(s) and len(s) < 160))


# ---------- 作者與單位 ----------

_SUPMAP = str.maketrans(_SUP, "0123456789")


def split_authors(line: str) -> list[dict]:
    """「王小明 1,2*、李大華 2」「Hsiao-Ming Wang1*, Ta-Hua Li2」→ 作者清單。

    名字後的數字（含上標字元）視為單位編號，星號／#／※ 視為報告者或通訊作者。"""
    s = N.fold_compat(line).translate(N.VARIANTS).translate(_SUPMAP)
    s = N.clean_space(s, join_cjk=False)
    s = re.sub(r"\s*(?:\band\b|&|＆)\s*", ", ", s)
    out = []
    # 兩字姓名中間的對齊空白：「張  靖」
    s = re.sub(rf"(^|[、，,；;]\s*)([{CJK}])\s+([{CJK}])(?=[\s\d*＊#※]*(?:[、，,；;]|$))", r"\1\2\3", s)
    if N.has_cjk(s):
        parts = re.split(r"\s*[、，,；;]\s*(?=[^\d\s*])|\s+(?=[" + CJK + r"])", s)
    else:
        # 英文：逗號後若接數字，屬於上標（1,2），不是分隔
        parts = re.split(r"\s*[,;，、]\s*(?=[A-Z])", s)
    for p in parts:
        p = p.strip(" ,，、;；")
        if not p:
            continue
        m = re.match(r"^(.*?)[\s]*([\d,\s*＊#※†a-e]*)$", p) if not N.has_cjk(p) else \
            re.match(r"^(.*?)\s*([\d,\s*＊#※†]*)$", p)
        name, marks = (m.group(1), m.group(2)) if m else (p, "")
        # 英文名尾端的 a-e 上標只在明顯是上標時（例如 "Wang a,b"）才去掉
        if not N.has_cjk(p) and re.search(r"[a-e]", marks) and not re.match(r"^\s", marks or " "):
            name, marks = p.rstrip("0123456789,*＊#※† "), p[len(p.rstrip("0123456789,*＊#※† ")):]
        name = name.strip(" *＊#※")
        if not name:
            continue
        if re.fullmatch(f"[{CJK} ]+", name):
            name = name.replace(" ", "")
        affil = [int(x) for x in re.findall(r"\d+", marks)]
        presenter = bool(re.search(r"[*＊#※]", marks + p))
        out.append({"name": name, "affil": affil, "presenter": presenter})
    return out


def split_affiliations(lines) -> list[str]:
    """「1 東海大學生命科學系」「2.Department of …」→ 依編號排列的單位清單。
    沒有編號時，每行一個單位。地址與 email 行會被丟掉。"""
    items: dict[int, str] = {}
    order = []
    for ln in lines:
        ln = N.fold_compat(ln).translate(_SUPMAP).strip()
        if not ln or is_pii_line(ln):
            continue
        m = re.match(r"^\(?(\d{1,2})\)?[.．、\s]*(.+)$", ln)
        if m and not re.match(r"^\d{3,}", ln):
            k, v = int(m.group(1)), m.group(2)
        else:
            k, v = (max(items) + 1 if items else 1), ln
            if order and not m:
                # 沒有編號的續行：接到前一個單位
                pass
        items[k] = v
        order.append(k)
    return [clean_text(re.sub(r"\s*[,，]?\s*\d{3,5}\s*[,，]?\s*$", "", items[k])) for k in sorted(items)]


def split_keywords(s) -> list[str]:
    if not s:
        return []
    s = N.fold_compat(str(s)).translate(N.VARIANTS)
    s = re.sub(r"^\s*[【\[(（]?\s*(關[鍵键]字|關[鍵键]詞|關[鍵键]字詞|key\s*-?\s*words?)\s*[】\])）]?\s*[:：]?\s*", "", s, flags=re.I)
    parts = re.split(r"\s*[、，,；;。/]\s*", s)
    out = []
    for p in parts:
        p = N.clean_space(p).strip(" .。")
        if p and len(p) < 80:
            out.append(p)
    return out


def record(**kw) -> dict:
    base = {"code": None, "type": None, "session": None, "title": None, "title_en": None,
            "authors": [], "authors_en": [], "affiliations": [], "abstract": None,
            "abstract_en": None, "keywords": [], "keywords_en": [], "file": None, "page": None, "flags": []}
    base.update(kw)
    return base


# ---------- OCR 文字 ----------

_S2T = None


def _big5(ch: str) -> bool:
    try:
        ch.encode("cp950")
        return True
    except UnicodeEncodeError:
        return False


_CJK_CH = re.compile(f"[{CJK}]")
# OCR 常把這些字認錯成簡體字形，s2t 轉出來也不對（「舆」多半是「與」而非「輿」）：不轉，只標記
_OCR_NO_CONVERT = set("舆")
# 日文舊字形／異體字（OCR 常見）→ 臺灣用字
_OCR_VARIANTS = str.maketrans({"様": "樣", "呑": "吞", "屛": "屏", "顚": "顛", "録": "錄", "産": "產",
                               "鈎": "鉤", "濶": "闊", "敍": "敘", "鶫": "鶇", "鑛": "礦", "仏": "佛"})
# Big5 沒有、但是正確的學術用字（化學、動物名），不列為疑似錯字
_OCR_OK = set("酶肽苷酞蟎獴蝽鴴鱲鰕鲴鰺鳙蠘磘黢徺櫊惪")
# 學名中混進一個漢字（「So画enompha」）：前後都是至少兩個英文字母
_CJK_IN_LATIN = re.compile(f"[A-Za-z]{{2}}[{CJK}][a-z]{{2}}")


def ocr_fix(s: str) -> tuple[str, list[str], int]:
    """OCR 文字的簡轉繁與疑似錯字掃描，回傳 (文字, 疑似錯字清單, 轉換字數)。

    只轉 Big5 以外的字（真正的簡體字，如「发」「键」「画」），逐字用 OpenCC s2t 轉換；
    「里、台、后、干、范、系、只」這些繁體也在用的字不動，避免把正確的字改錯。
    日文舊字形（様、呑…）改成臺灣用字。轉不了的 Big5 以外漢字（如「舆」「曱」，學術用字除外）
    與夾在學名中的漢字（「So画enompha」）只標記、不修改。"""
    global _S2T
    if not s:
        return s, [], 0
    if _S2T is None:
        import opencc
        _S2T = opencc.OpenCC("s2t")
    s = N.fold_compat(s).translate(N.VARIANTS)
    s2 = s.translate(_OCR_VARIANTS)
    n = sum(1 for a, b in zip(s, s2) if a != b)
    s = s2
    out = []
    for ch in s:
        if _CJK_CH.match(ch) and not _big5(ch) and ch not in _OCR_NO_CONVERT:
            t = _S2T.convert(ch)
            if t != ch and all(_big5(x) for x in t):
                out.append(t)
                n += 1
                continue
        out.append(ch)
    s = "".join(out)
    # 「APX以ascorbate」「D-loop與cytochrome」：中英夾雜的正常虛詞，不算
    suspects = [m.group(0) for m in _CJK_IN_LATIN.finditer(s) if m.group(0)[2] not in "以和與及或的為在是"]
    suspects += [ch for ch in s if _CJK_CH.match(ch) and not _big5(ch) and ch not in _OCR_OK]
    return s, suspects, n
