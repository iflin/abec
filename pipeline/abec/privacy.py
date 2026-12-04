"""個資過濾與檢查。

在寫出任何資料前執行：
1. 從單位、作者、摘要等文字欄位移除 email、電話、門牌地址。
2. 移除後再掃一次，仍有 email、電話或門牌地址就中止建置（寧可失敗也不要外流）。
   錯誤訊息不印出比對到的內容，避免個資出現在終端機紀錄裡。
"""

from __future__ import annotations

import re

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+\s*(?:@|＠|\(at\)|\[at\])\s*[A-Za-z0-9-]+(?:\s*\.\s*[A-Za-z0-9-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\+?886[-\s]?|\(0\d\)\s?|0\d{1,2}[-\s])\d{3,4}[-\s]?\d{3,4}(?!\d)|(?<!\d)09\d{2}[-\s]?\d{3}[-\s]?\d{3}(?!\d)")
# 臺灣門牌地址：縣市＋（鄉鎮市區）＋路街巷弄＋號；也涵蓋數字遺失的「0巷號」
ADDRESS = re.compile(
    r"(?:[臺台]灣省?)?(?:\d{3,6}\s*)?[一-鿿]{1,3}[縣市][一-鿿]{1,4}?[鄉鎮市區]?"
    r"[一-鿿\d]{1,8}(?:路|街|大道)(?:[一二三四五六七八九十\d]+段)?[\d\s]*(?:巷[\d\s]*)?(?:弄[\d\s]*)?\d*\s*號(?:[\d\s]*樓)?")

# 英文門牌（只用在單位欄；題目可能出現「數字＋Road」等正常用語）：
# 「1525 Bernice Street」「250 Kuo-Kuang Road」「No. 1, Sec. 4, Roosevelt Rd.」
_ST = r"(?:Road|Rd|Street|St|Avenue|Ave|Boulevard|Blvd|Lane|Ln|Alley|Highway|Hwy)\b\.?"
_NAME = r"(?:[A-Z][\w'.-]*\s+){0,3}"
EN_STREET = re.compile(
    # 臺式寫法：No. 1, Sec. 4, Roosevelt Rd.（段可有可無）
    r"\bNo\.?\s*\d{1,5}(?:-\d+)?,\s*(?:Sec(?:tion|\.)?\s*\d+,\s*)?" + _NAME + _ST
    # 一般寫法：250 Kuo-Kuang Road（後面可接 , Sec. 2）
    + r"|\b\d{1,5}(?:-\d+)?,?\s+" + _NAME + _ST + r"(?:,?\s*Sec(?:tion|\.)?\s*\d+)?")
# 郵遞區號：城市或國名後的 3–6 碼數字（「Taichung 402」「Taiwan, 202-24」）只刪數字
EN_ZIP = re.compile(
    r"\b((?:Taipei|New Taipei|Taichung|Tainan|Kaohsiung|Hsinchu|Keelung|Chiayi|Taoyuan|Pingtung|Hualien|"
    r"Taitung|Yilan|Ilan|Nantou|Changhua|Yunlin|Miaoli|Penghu|Kinmen|Taiwan|TAIWAN|R\.?O\.?C\.?)(?: City| County)?)"
    r",?\s+\d{3}(?:-?\d{2,3})?\b")
AFFIL_FIELDS = ("affiliation", "affiliations")

TEXT_FIELDS = ("affiliation", "abstract", "abstract_en", "title", "title_en")
LIST_FIELDS = ("affiliations", "keywords", "keywords_en")


def _clean(s: str) -> tuple[str, int]:
    n = 0
    for pat in (EMAIL, PHONE, ADDRESS):
        s, k = pat.subn("", s)
        n += k
    if n:
        s = re.sub(r"[、，,;；]\s*(?=$|[、，,;；])", "", s).strip(" 、，,;；")
    return s, n


def _clean_affil(s: str) -> tuple[str, int]:
    s, n1 = EN_STREET.subn("", s)
    s, n2 = EN_ZIP.subn(r"\1", s)
    if n1:  # 刪掉門牌後留下的「, ,」或「（, 」
        s = re.sub(r"\s*,\s*(?:,\s*)+", ", ", s)
        s = re.sub(r"([（(])\s*,\s*", r"\1", s)
        s = re.sub(r",\s*([）)])", r"\1", s)
    return s, n1 + n2


def scrub(records: list[dict]) -> dict[str, int]:
    """就地移除個資，回傳 {id: 移除數}。"""
    removed: dict[str, int] = {}
    for r in records:
        total = 0
        for f in TEXT_FIELDS:
            if isinstance(r.get(f), str):
                r[f], n = _clean(r[f])
                total += n
        for f in LIST_FIELDS:
            if isinstance(r.get(f), list):
                out = []
                for x in r[f]:
                    if isinstance(x, str):
                        x, n = _clean(x)
                        total += n
                        if x:
                            out.append(x)
                    else:
                        out.append(x)
                r[f] = out
        if isinstance(r.get("affiliation"), str):
            r["affiliation"], n = _clean_affil(r["affiliation"])
            total += n
        if isinstance(r.get("affiliations"), list):
            cleaned = [_clean_affil(x) if isinstance(x, str) else (x, 0) for x in r["affiliations"]]
            r["affiliations"] = [x for x, _ in cleaned]
            total += sum(n for _, n in cleaned)
        for a in (r.get("authors") or []) + (r.get("authors_en") or []):
            a["name"], n = _clean(a.get("name", ""))
            total += n
        # raw 只留在私有資料中，但同樣清掉
        for k, v in list((r.get("raw") or {}).items()):
            if isinstance(v, str):
                r["raw"][k], n = _clean(v)
                total += n
        if total:
            removed[r["id"]] = total
            r["flags"] = sorted(set(r["flags"]) | {"pii_removed"})
    return removed


def assert_clean(records: list[dict]) -> None:
    import json
    for r in records:
        s = json.dumps(r, ensure_ascii=False)
        for name, pat in (("email", EMAIL), ("電話", PHONE)):
            m = pat.search(s)
            if m:
                raise SystemExit(f"個資檢查失敗：{r['id']} 仍含{name}，停止建置。")
        # 門牌地址：中文看所有公開文字欄位，英文只看單位欄
        texts = [r.get(f) for f in TEXT_FIELDS] + [x for f in LIST_FIELDS for x in (r.get(f) or [])]
        affil = [r.get("affiliation")] + list(r.get("affiliations") or [])
        for name, pat, vals in (("中文門牌地址", ADDRESS, texts), ("英文門牌地址", EN_STREET, affil)):
            if any(isinstance(v, str) and pat.search(v) for v in vals):
                raise SystemExit(f"個資檢查失敗：{r['id']} 仍含{name}，停止建置。")
