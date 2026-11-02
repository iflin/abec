"""P4：從有文字層的原始檔重新轉出各篇發表。

每個年份一個模組（y2009.py…），提供：

    YEAR: int
    ABSTRACT_LEVEL: "digital" | "ocr" | "none"   # 摘要來源等級
    def extract(cfg: dict) -> list[dict]          # 回傳「原始檔紀錄」
    STAR = "presenter" | "corresponding"        # 作者名旁 * 的意思（預設報告者）
    MATCH_BY_CODE = False                       # True：先以議程編號對應既有紀錄

原始檔紀錄（SourceRecord）的欄位，沒有就給 None 或空清單：

    code          議程編號（如 "OA01"、"P-12"）
    type          "oral" | "poster" | "keynote" | "unknown" | None（原始檔沒寫）
    session       場次／組別
    title         中文題目（或唯一題目）
    title_en      英文題目
    authors       [{"name": str, "affil": [int, ...], "presenter": bool}]，affil 為
                  affiliations 的 1 起算編號；presenter 為名字旁有 * / # 標記（語意見 STAR）
    authors_en    英文作者（與 authors 同格式，原始檔同時列中英文時才填）
    affiliations  [str]（依上標編號排序；已去除地址、email）
    abstract      中文（或唯一語言）摘要，已接回硬換行
    abstract_en   英文摘要（兩種語言都有時）
    keywords      [str]
    keywords_en   [str]
    file          來源檔名（不含路徑）
    page          頁碼（PDF 頁 1 起算；Word 用段落序號時寫 "¶123"）
    flags         原始檔本身的問題標記（如 "abstract_damaged_in_source"），併入紀錄的 flags

文字一律經 common.clean_* 正規化。email、電話、地址一律不輸出。
"""

from __future__ import annotations

import importlib

YEARS = [1995, 1998, 2008, 2009, 2011, 2012, 2013, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2026]


def module(year: int):
    return importlib.import_module(f"{__name__}.y{year}")


def available() -> list[int]:
    out = []
    for y in YEARS:
        try:
            module(y)
        except ModuleNotFoundError:
            continue
        out.append(y)
    return out
