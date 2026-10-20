"""2011：各屆動物行為研討會資料-2/2011/2011-論文集.pdf（Word 轉出，164 頁）。

PDF 的中文字型沒有 ToUnicode，以 sources/cidmaps/2011.json 解碼（見 pdfglyph.py、
pipeline/tools/learn_cidmap.py）。OCR 版（2011-論文集_OCR.docx，_ocr2011.py）只當骨架：
決定題目行數、場次；文字一律取自 PDF。作者旁的 * 是報告者。
"""

from __future__ import annotations

import re

from . import _ocr2011
from . import _pdf1112 as P
from . import common as C

YEAR = 2011
ABSTRACT_LEVEL = "digital"
NAME_FALLBACK = True  # 人名罕用字的字形解碼不可靠：與主總表只差一字時採主總表（見 reparse._authors_out）
FILE = "2011-論文集.pdf"
CODE_RE = re.compile(r"^[OP][A-K]-\d{2}$")
KEYNOTE_RE = re.compile(r"^(開幕演說|專題演講)")


def extract(cfg) -> list[dict]:
    path = C.raw_main(cfg) / str(YEAR) / FILE
    return P.extract(path, YEAR, _ocr2011.extract(cfg), CODE_RE, KEYNOTE_RE, star="presenter")
