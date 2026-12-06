"""文字正規化。

原則：原始值另外保留，這裡只產生「正規化值」，並回報做了哪些修改，
讓品質報告能追蹤每一種修正的次數。規則依據原團隊的《編輯原則》：
全形標點、半形數字、使用「臺」、單位去掉「國立／私立／臺灣省」。
"""

from __future__ import annotations

import re
import unicodedata

CJK = r"㐀-䶿一-鿿"
_CJK_RE = re.compile(f"[{CJK}]")

# 異體字與 OCR 常見的舊字形，統一成臺灣常用字。
VARIANTS = str.maketrans({
    "硏": "研", "爲": "為", "鎭": "鎮", "眞": "真", "敎": "教", "旣": "既",
    "卽": "即", "淸": "清", "靑": "青", "値": "值", "丶": "、",
    "ㆍ": "・",
})

# 「台」→「臺」只替換地名與校名，避免誤改「平台」「舞台」等詞。
# 2026-12 起題目、單位、組別等原始紀錄依原文保留「台」「臺」，text()／title() 預設不再轉換；
# 比對時（dedupe、reparse、crosscheck 的比對鍵）才把兩字視為同字。
TAI_WORDS = ["台灣", "台北", "台中", "台南", "台東", "台大", "台師大", "台江"]

# 疑似簡體字（只標示、不自動轉換）。
SIMPLIFIED_HINTS = set("发们这个为国学说时会来对过还进经现动应头问种业门东车马鸟鱼龟虫类关键价报观鳗猪调预")

LATIN_BINOMIAL_GLUED = re.compile(r"\(([A-Z][a-z]{3,}[a-z]{9,})\)|（([A-Z][a-z]{3,}[a-z]{9,})）")


def has_cjk(s: str) -> bool:
    return bool(_CJK_RE.search(s or ""))


def fold_compat(s: str) -> str:
    """只把相容漢字（U+F900–FAFF、U+2F800–2FA1F）與部首區塊做 NFKC，
    不動全形標點。"""
    out = []
    for ch in s:
        cp = ord(ch)
        if 0xF900 <= cp <= 0xFAFF or 0x2F800 <= cp <= 0x2FA1F or 0x2F00 <= cp <= 0x2FDF:
            out.append(unicodedata.normalize("NFKC", ch))
        else:
            out.append(ch)
    return "".join(out)


def clean_space(s: str, *, join_cjk: bool = True) -> str:
    s = s.replace("　", " ").replace("\xa0", " ")
    s = re.sub(r"[​-‍﻿]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    # 中文字之間不該有空白
    if join_cjk:
        s = re.sub(f"(?<=[{CJK}]) (?=[{CJK}])", "", s)
    return s


def tai_to_tai(s: str) -> str:
    for w in TAI_WORDS:
        s = s.replace(w, "臺" + w[1:])
    return s


_HALF2FULL = {",": "，", ":": "：", ";": "；", "?": "？", "!": "！"}
_FULL2HALF = {"，": ", ", "：": ": ", "；": "; ", "？": "?", "！": "!", "（": "(", "）": ")"}


def punct(s: str) -> str:
    """中文字串：括號一律全形；逗號、冒號等緊接中文時改全形。
    純英文字串：全形標點改半形。"""
    if has_cjk(s):
        s = s.replace("(", "（").replace(")", "）")
        s = re.sub(r"\s*（\s*", "（", s)
        s = re.sub(r"\s*）\s*", "）", s)
        s = re.sub(f"(?<=[{CJK}）])\\s*([,:;?!])\\s*",
                   lambda m: _HALF2FULL[m.group(1)], s)
        s = re.sub(r"\s*([，：；？！、。])\s*", r"\1", s)
    else:
        for k, v in _FULL2HALF.items():
            s = s.replace(k, v)
        s = re.sub(r"\s+([,:;?!)])", r"\1", s)
        s = re.sub(r"\(\s+", "(", s)
        s = re.sub(r"\s+", " ", s).strip()
    return s


def dedupe_repeat(s: str) -> str | None:
    """偵測「A：A」「A A」這類整段重複，回傳修正值；沒有重複則回傳 None。"""
    t = s.strip()
    m = re.fullmatch(r"(.{4,}?)\s*[:：]?\s*\1", t)
    if m:
        return m.group(1).strip()
    return None


def text(s, *, tai=False) -> tuple[str, list[str]]:
    """一般文字欄位（題目、單位）。回傳 (正規化值, 修改標記)。"""
    if s is None:
        return "", []
    raw = str(s)
    changes = []
    v = fold_compat(raw)
    if v != raw:
        changes.append("compat_char")
    v2 = v.translate(VARIANTS)
    if v2 != v:
        changes.append("variant_char")
    v = clean_space(v2)
    if tai:
        v3 = tai_to_tai(v)
        if v3 != v:
            changes.append("tai")
        v = v3
    v4 = punct(v)
    if v4 != v:
        changes.append("punct")
    return v4, changes


def title(s) -> tuple[str, list[str], list[str]]:
    """題目：回傳 (正規化值, 修改標記, 待審標記)。"""
    v, changes = text(s)
    flags = []
    rep = dedupe_repeat(v)
    if rep:
        v = rep
        changes.append("repeat_removed")
    if v.endswith(("……", "...", "…")):
        flags.append("title_truncated")
    if "?" in v and has_cjk(v) and re.search(f"[{CJK}]\\?[{CJK}]", v):
        flags.append("lost_char")
    if any(c in SIMPLIFIED_HINTS for c in v):
        flags.append("simplified_char")
    if LATIN_BINOMIAL_GLUED.search(v):
        flags.append("binomial_glued")
    if not v:
        flags.append("title_missing")
    return v, changes, flags


AFFIL_DROP = re.compile(r"^(國立|私立|臺灣省立|臺灣省|台灣省)")


def affiliation(s) -> tuple[str, list[str]]:
    v, changes = text(s)
    parts = [p for p in re.split(r"[、;；]|(?<=[系所科院中心處館])\s*[,，]\s*", v) if p.strip()] if has_cjk(v) else [v]
    out = []
    for p in parts:
        p = re.sub(r"^\s*\d+\s*[.．、]?\s*", "", p).strip()
        p2 = AFFIL_DROP.sub("", p)
        if p2 != p:
            changes.append("affil_prefix")
        out.append(p2)
    return "、".join(x for x in out if x), changes


# ---------- 作者 ----------

_AUTHOR_SPLIT = re.compile(r"\s*(?:、|，|,|；|;|&|＆|\band\b)\s*")
_NUM_PREFIX = re.compile(r"^(?:[0-9lI]{1,3}\s*[.．、]\s*|[0-9]{1,2}(?=[" + CJK + r"]))")
_SUP_SUFFIX = re.compile(r"[\s0-9,，*＊#†‡]+$")


def authors(s) -> tuple[list[dict], list[str], list[str]]:
    """把作者字串拆成清單。每位作者：{"name", "raw", "presenter"}。

    處理：各種分隔符號、名字前的單位編號（「1.王小明」「12.楊雅雯」）、
    名字後的上標數字與星號（星號視為報告者標記）。
    中文名之間只用空白分隔（「梁若華 林雨德」）也會拆開。"""
    if s is None or str(s).strip() in ("", "-", "None"):
        return [], [], ["authors_missing"]
    raw = fold_compat(str(s)).translate(VARIANTS)
    raw = clean_space(raw, join_cjk=False)
    changes, flags = [], []
    if has_cjk(raw):
        parts = _AUTHOR_SPLIT.split(raw)
        # 中文姓名之間只有空白
        expanded = []
        for p in parts:
            if re.fullmatch(f"[{CJK}]{{2,4}}(?: [{CJK}]{{2,4}})+", p.strip()):
                expanded.extend(p.split(" "))
                changes.append("author_space_split")
            else:
                expanded.append(p)
        parts = expanded
    else:
        # 英文作者：用逗號、and、& 分隔；保留「C. H. Yang」這類縮寫
        parts = re.split(r"\s*(?:、|,|;|&|\band\b)\s*", raw)
        parts = [p for p in parts if p.strip()]
        # 「Lin、 Yu-Che、Yang、 Man-Miao」：姓、名分開列出時，兩兩合併成「Yu-Che Lin」
        if (len(parts) >= 2 and len(parts) % 2 == 0
                and all(re.fullmatch(r"[A-Z][a-z]+", parts[i].strip()) for i in range(0, len(parts), 2))
                and all("-" in parts[i] or " " in parts[i].strip() for i in range(1, len(parts), 2))):
            parts = [f"{parts[i + 1].strip()} {parts[i].strip()}" for i in range(0, len(parts), 2)]
            changes.append("author_surname_pairs_joined")
        elif (len(parts) >= 2 and len(parts) % 2 == 0
                and all("-" in parts[i] and " " not in parts[i].strip() for i in range(0, len(parts), 2))
                and all(re.fullmatch(r"[A-Z][a-z]+", parts[i].strip()) for i in range(1, len(parts), 2))):
            parts = [f"{parts[i].strip()} {parts[i + 1].strip()}" for i in range(0, len(parts), 2)]
            changes.append("author_surname_pairs_joined")
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        presenter = "*" in p or "＊" in p
        q = _NUM_PREFIX.sub("", p)
        q = _SUP_SUFFIX.sub("", q).strip()
        q = q.strip("*＊ ")
        if q != p:
            changes.append("author_marks_removed")
        if not q:
            continue
        if re.fullmatch(f"[{CJK} ]+", q):
            q = q.replace(" ", "")
        if has_cjk(q) and "?" in q:
            flags.append("author_lost_char")
        if re.search(r"[ㄅ-ㄩ]", q):
            flags.append("author_bopomofo")
        if has_cjk(q) and len(q) > 6 and not re.search(r"[A-Za-z]", q):
            flags.append("author_suspicious_length")
        out.append({"name": q, "presenter": presenter})
    if not out:
        flags.append("authors_missing")
    return out, sorted(set(changes)), sorted(set(flags))


def name_variants(name: str) -> list[str]:
    """「陳冠樺 (Guan-Hua Chen)」→ ["陳冠樺", "Guan-Hua Chen"]。"""
    name = (name or "").replace("（", "(").replace("）", ")")
    inner = re.findall(r"\(([^)]*)\)", name)
    outer = re.sub(r"\([^)]*\)", "", name).strip()
    return [x.strip() for x in [outer, *inner] if x.strip()]


def name_key(name: str) -> str:
    """比對用的姓名鍵：忽略大小寫、空白、句點、連字號。"""
    return re.sub(r"[\s.\-‧·・]", "", (name or "")).lower()


# ---------- 受控詞彙 ----------

def ptype(form, group=None) -> tuple[str, list[str]]:
    f = str(form or "").strip()
    g = str(group or "").strip()
    if g == "專題演講" or f in ("主題演講", "專題演講"):
        return "keynote", []
    if f.startswith("口頭") and ("海報" in f and ("如果" in f or "改" in f)):
        return "unknown", ["type_from_registration_form"]
    if f.startswith("口頭"):
        return "oral", []
    if f in ("海報", "壁報") or f.startswith("海報") or f.startswith("壁報"):
        return "poster", []
    return "unknown", ["type_missing"]


def competition(v):
    s = str(v or "").strip().lower()
    if s in ("參與", "是", "yes", "y", "參加", "v", "1"):
        return True
    if s in ("不參與", "否", "no", "n", "不參加", "0"):
        return False
    return None
