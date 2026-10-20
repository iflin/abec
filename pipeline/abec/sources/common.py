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


def clean_text(s, *, tai=True) -> str:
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
            "abstract_en": None, "keywords": [], "keywords_en": [], "file": None, "page": None}
    base.update(kw)
    return base
