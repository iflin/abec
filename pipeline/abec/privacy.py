"""個資過濾與檢查。

在寫出任何資料前執行：
1. 從單位、作者、摘要等文字欄位移除 email、電話、門牌地址。
2. 移除後再掃一次，仍有 email 或電話就中止建置（寧可失敗也不要外流）。
"""

from __future__ import annotations

import re

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+\s*(?:@|＠|\(at\)|\[at\])\s*[A-Za-z0-9-]+(?:\s*\.\s*[A-Za-z0-9-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\+?886[-\s]?|\(0\d\)\s?|0\d{1,2}[-\s])\d{3,4}[-\s]?\d{3,4}(?!\d)|(?<!\d)09\d{2}[-\s]?\d{3}[-\s]?\d{3}(?!\d)")
# 臺灣門牌地址：縣市＋（鄉鎮市區）＋路街巷弄＋號；也涵蓋數字遺失的「0巷號」
ADDRESS = re.compile(
    r"(?:[臺台]灣省?)?(?:\d{3,6}\s*)?[一-鿿]{1,3}[縣市][一-鿿]{1,4}?[鄉鎮市區]?"
    r"[一-鿿\d]{1,8}(?:路|街|大道)(?:[一二三四五六七八九十\d]+段)?[\d\s]*(?:巷[\d\s]*)?(?:弄[\d\s]*)?\d*\s*號(?:[\d\s]*樓)?")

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
                raise SystemExit(f"個資檢查失敗：{r['id']} 仍含{name}「{m.group(0)}」，停止建置。")
