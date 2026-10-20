"""2012：各屆動物行為研討會資料-1/2012/2012摘要集.pdf（Word 轉出，158 頁）。

PDF 的中文字型沒有 ToUnicode，以 sources/cidmaps/2012.json 解碼（見 pdfglyph.py、
pipeline/tools/learn_cidmap.py）。OCR 版（2012摘要集_OCR.docx，_ocr2012.py）只當骨架：
決定題目行數、場次；文字一律取自 PDF。作者旁的 # 是報告者、* 是通訊作者
（parser 直接輸出 presenter／corresponding，所以 STAR 用預設值）。
"""

from __future__ import annotations

import re

from . import _ocr2012
from . import _pdf1112 as P
from . import common as C

YEAR = 2012
ABSTRACT_LEVEL = "digital"
NAME_FALLBACK = True  # 人名罕用字的字形解碼不可靠：與主總表只差一字時採主總表（見 reparse._authors_out）
FILE = "2012摘要集.pdf"
CODE_RE = re.compile(r"^[OP][0-9FT]-\d{2}$")
# 專題演講標題字型（華康黑體）的字形無法解碼，以字級與「〓」判斷
KEYNOTE_RE = re.compile(r"^(開幕演說|專題演講|〓+)")


def extract(cfg) -> list[dict]:
    path = C.raw_extra(cfg) / str(YEAR) / FILE
    return P.extract(path, YEAR, _ocr2012.extract(cfg), CODE_RE, KEYNOTE_RE, star="corresponding")
