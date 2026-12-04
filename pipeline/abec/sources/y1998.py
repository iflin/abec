"""1998：「1998年動物行為暨生態研討會（大會手冊及論文摘要）」掃描本，72 篇（口頭 59、壁報 13）。

來源：
  - 1998/1998動行摘要掃描.pdf（vFlat 掃描 99 頁，已攤平、白平衡；沒有可用的文字層）
      p1–2 封面　p3 目錄　p4 議程　p5–8 論文宣讀順序表（手冊 II–V）　p9 壁報一覽（VI）
      p10–88 摘要（手冊第 1–79 頁，PDF 頁 = 手冊頁 + 9；1–66 口頭、67–79 壁報）
      p89–94 參加人員通訊錄（個資，不讀）　p95 平面圖
      p96–98 另外夾入的重打稿：p96 南仁山古湖四節蜉蝣（手冊 18 頁原稿褪色）、
      p97 自動錄音系統（手冊 75 頁）、p98 合歡山高山田鼠的英文題目修訂稿（手冊 2 頁）
      p99 封底
  - 1998/1998動行摘要文字辨識.txt：同一份 PDF 的 vFlat OCR，99 個區塊（以兩個以上空行分隔）
    依序對應 PDF 99 頁；混有簡體字形，少數褪色頁是亂碼。
  - 舊筆電「研討會圖檔/2001」IMAG0198–0310 與「2001重掃」IMAG0325–0352：同一本手冊的翻拍
    （資料夾誤標 2001）。約 25 張 JPEG 資料毀損（條紋），重掃 28 張補拍毀損頁但轉了 90°；
    PDF 完整清楚，因此以 PDF 為準，照片只作為褪色頁的人工判讀依據（PHOTOS 對照表）。

OCR 快取：data/extra/ocr1998/p<PDF頁>.txt，每頁一檔，檔頭 # 行記來源（PDF 頁、手冊頁、
照片檔名、文字來源），「---」之後是文字。build_cache() 由舊 OCR 切頁產生（已存在的檔不覆蓋）；
vFlat OCR 失敗的頁（p25、p56、p58）已依頁面圖／照片人工判讀，檔頭標「人工判讀」；
OCR 漏掉作者行的 p43 已補上，檔頭標「人工補正」。
extract() 只讀快取，不跑 OCR。tesseract chi_tra 在這份掃描上的錯字遠多於 vFlat，未採用。

版面：題目（1–2 行）／作者（「、」分隔，* 為報告人，上標數字常被 OCR 成 '「‘" 等符號）／
單位（0–3 行）／摘要；最後一行是手冊頁碼。摘要跨頁時，下一頁開頭直接是內文。
場次取自論文宣讀順序表（SCHEDULE）；壁報 13 篇場次為「壁報展示」。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from .. import config
from . import common as C
from . import proof

YEAR = 1998
ABSTRACT_LEVEL = "ocr"
STAR = "presenter"

FILE = "1998動行摘要掃描.pdf"
OCR_TXT = "1998動行摘要文字辨識.txt"
CACHE = config.REPO / "data" / "extra" / "ocr1998"
PROOF = CACHE / "proof"   # 重做 OCR（pipeline/tools/reocr.py）後逐頁對照原稿校對的文字
CJK = C.CJK

FIRST_ABS, LAST_ABS = 10, 88          # 摘要頁（PDF 頁）
OFFSET = 9                            # PDF 頁 = 手冊頁 + 9
LAST_ORAL = 66                        # 手冊 1–66 頁口頭、67–79 壁報
# 摘要的續頁（其餘摘要頁都是一篇的開頭；_is_start() 可用來檢查）
CONT = {16, 22, 32, 47, 58, 63, 71}
# 原稿褪色、改用夾入的重打稿文字：手冊頁所在 PDF 頁 → 重打稿 PDF 頁
REPRINT = {27: 96, 84: 97}

# PDF 頁 → 照片（同一本手冊的翻拍；* 表示 JPEG 毀損，重掃為 2001重掃/ 下的檔案）
PHOTOS = {
    1: ["IMAG0198"], 3: ["IMAG0199"], 4: ["IMAG0200"], 5: ["IMAG0202"],
    6: ["IMAG0203-1", "IMAG0203-2"], 7: ["IMAG0204-1", "IMAG0204-2"],
    8: ["IMAG0205-1", "IMAG0205-2"], 9: ["IMAG0206-1", "IMAG0206-2"],
    10: ["IMAG0207"], 11: ["IMAG0208"], 12: ["IMAG0209"], 13: ["IMAG0210"], 14: ["IMAG0211"],
    15: ["IMAG0212-1", "IMAG0212-2"], 16: ["IMAG0213"], 17: ["IMAG0214-1", "IMAG0214-2"],
    18: ["IMAG0215"], 19: ["IMAG0216"], 20: ["IMAG0217"], 21: ["IMAG0218-1", "IMAG0218-2"],
    22: ["IMAG0219"], 23: ["IMAG0220"], 24: ["IMAG0221"], 25: ["IMAG0222"],
    26: ["IMAG0223-1", "IMAG0223-2", "IMAG0224*"], 27: ["IMAG0225", "2001重掃/IMAG0325"],
    28: ["IMAG0226"], 29: ["IMAG0227*", "2001重掃/IMAG0326"], 30: ["IMAG0228"],
    31: ["IMAG0229", "IMAG0230"], 32: ["IMAG0231"], 33: ["IMAG0232"], 34: ["IMAG0233"],
    35: ["IMAG0234"], 36: ["IMAG0235"], 37: ["IMAG0236"], 38: ["IMAG0237"], 39: ["IMAG0238"],
    40: ["IMAG0239"], 41: ["IMAG0240"], 42: ["IMAG0241"], 43: ["IMAG0242"], 44: ["IMAG0243"],
    45: ["IMAG0244"], 46: ["IMAG0245-1", "IMAG0245-2"], 47: ["IMAG0246"], 48: ["IMAG0247"],
    49: ["IMAG0248"], 50: ["IMAG0249"], 51: ["IMAG0250-1", "IMAG0250-2"],
    52: ["IMAG0251-1", "IMAG0251-2"], 53: ["IMAG0252", "IMAG0253"], 54: ["IMAG0254", "IMAG0255"],
    55: ["IMAG0256"], 56: ["IMAG0257"], 57: ["IMAG0258", "IMAG0259"], 58: ["IMAG0260"],
    59: ["IMAG0261"], 60: ["IMAG0262"], 61: ["IMAG0263"],
    62: ["IMAG0264*", "IMAG0265", "2001重掃/IMAG0327"], 63: ["IMAG0266"], 64: ["IMAG0267"],
    65: ["IMAG0268", "IMAG0269"], 66: ["IMAG0270", "IMAG0271"], 67: ["IMAG0272", "2001重掃/IMAG0328"],
    68: ["IMAG0273"], 69: ["IMAG0274"], 70: ["IMAG0275", "IMAG0276*", "2001重掃/IMAG0329"],
    71: ["IMAG0277"], 72: ["IMAG0278*", "2001重掃/IMAG0330"], 73: ["IMAG0279", "IMAG0280"],
    74: ["IMAG0281*", "2001重掃/IMAG0331"], 75: ["IMAG0282"], 76: ["IMAG0283"], 77: ["IMAG0284"],
    78: ["IMAG0285*", "IMAG0286*", "2001重掃/IMAG0332", "2001重掃/IMAG0333"],
    79: ["IMAG0287*", "IMAG0310*", "2001重掃/IMAG0334"], 80: ["IMAG0288*", "2001重掃/IMAG0335"],
    81: ["IMAG0289"], 82: ["IMAG0290*", "IMAG0291*", "IMAG0292*", "2001重掃/IMAG0336"],
    83: ["IMAG0293"], 84: ["IMAG0294*", "2001重掃/IMAG0337"], 85: ["IMAG0295"],
    86: ["IMAG0296*", "2001重掃/IMAG0338"], 87: ["IMAG0300*", "2001重掃/IMAG0339"],
    88: ["IMAG0301*", "2001重掃/IMAG0340"],
    89: ["IMAG0302-1*", "IMAG0302-2", "2001重掃/IMAG0341", "2001重掃/IMAG0342"],
    90: ["IMAG0303-1*", "IMAG0303-2*", "2001重掃/IMAG0343", "2001重掃/IMAG0344"],
    91: ["IMAG0304-1*", "IMAG0304-2*", "2001重掃/IMAG0345", "2001重掃/IMAG0346"],
    93: ["IMAG0305-1*", "IMAG0305-2*", "2001重掃/IMAG0347", "2001重掃/IMAG0348"],
    94: ["IMAG0306-1*", "IMAG0306-2*", "2001重掃/IMAG0349", "2001重掃/IMAG0350"],
    95: ["IMAG0307", "IMAG0308*", "2001重掃/IMAG0351", "2001重掃/IMAG0352"],
    98: ["IMAG0309"], 99: ["IMAG0201"],
}

# 論文宣讀順序表（手冊 II–V）：(日, 組別, 主持人, 手冊頁)
SCHEDULE = [
    (6, "動物行為組", "楊平世", [1, 2, 3, 4, 5, 6, 8, 9]),
    (6, "族群生態組", "程一駿", [19, 20, 21, 22, 24, 25, 26, 27]),
    (6, "生活史與族群變遷", "呂光洋", [36, 37, 39, 40, 41, 42, 43, 44]),
    (6, "分子及生理生態", "楊懿如", [55, 56, 57, 58, 59, 60, 61, 63]),
    (7, "動物行為組", "徐嘉宏", [10, 11, 12, 14, 15, 16, 17, 18]),
    (7, "族群生態組", "關永才", [28, 29, 30, 31, 32, 33, 34, 35]),
    (7, "生活史與族群變遷", "趙榮台", [45, 46, 47, 48, 50, 51, 52, 53]),
    (7, "分子及生理生態", "曾晴賢", [64, 65, 66]),
]
_SESSION = {p: g for _, g, _, ps in SCHEDULE for p in ps}
# 校對稿齊全時改用校對稿（題目、作者、單位也以原稿為準，見 reparse.run）
PROOFREAD = proof.complete(PROOF, range(FIRST_ABS, LAST_ABS + 1))


# ---------- 快取 ----------

def build_cache(cfg, force=False) -> int:
    """舊 OCR 文字檔切成每頁一檔寫入快取（摘要頁與重打稿頁）。檔頭有「人工」（人工判讀、人工補正）的檔不覆蓋。"""
    s = (C.raw_main(cfg) / "1998" / OCR_TXT).read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\n\n+", s)
    assert len(blocks) == 99, len(blocks)
    CACHE.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in [*range(FIRST_ABS, LAST_ABS + 1), *REPRINT.values()]:
        f = CACHE / f"p{p:03d}.txt"
        if f.exists() and (not force or "人工" in f.read_text(encoding="utf-8")):
            continue
        book = p - OFFSET if p <= LAST_ABS else None
        photos = "、".join(x.rstrip("*") + ".JPG" + ("（毀損）" if x.endswith("*") else "")
                          for x in PHOTOS.get(p, [])) or "無"
        head = [f"# 來源：{FILE} 第 {p} 頁" + (f"（手冊第 {book} 頁）" if book else "（夾入的重打稿）"),
                f"# 照片：{photos}",
                f"# 文字：{OCR_TXT} 第 {p} 區塊（vFlat OCR，未校對）"]
        lines = [ln.rstrip() for ln in blocks[p - 1].split("\n") if ln.strip()]
        f.write_text("\n".join(head + ["---"] + lines) + "\n", encoding="utf-8")
        n += 1
    return n


def _read(p: int) -> list[str]:
    t = (CACHE / f"p{p:03d}.txt").read_text(encoding="utf-8")
    body = t.split("\n---\n", 1)[1]
    lines = [ln.strip() for ln in body.split("\n") if ln.strip()]
    # 頁尾：頁碼與掃描雜點（「21)」「日」）
    while lines and (_is_noise(lines[-1]) or len(lines[-1]) <= 1):
        lines.pop()
    return lines


# ---------- 解析 ----------

# 頁碼、上標、掃描雜點（「1」「(0)」「IA」「B!」「斗」）
_NOISE = re.compile(r"^(?:[\d()|.,!'\"「」‘’“”*IVXABCDEHST+$]{1,4}|[斗那])$")
_AFFIL = re.compile(r"大學|學院|研究所|研究院|研究中心|保育中心|博物館|基金會|學會|國中|備處|系$|所$|組$")
_MARK = "「」‘’“”'\"*＊#※"


def _is_noise(s: str) -> bool:
    return bool(_NOISE.match(s.replace(" ", "")))


def _is_author_line(s: str) -> bool:
    core = re.sub(f"[{_MARK}\\d?？\\s]", "", s)
    names = re.split(r"[、,，]", core)
    return len(names) >= 1 and all(1 <= len(n) <= 4 for n in names) and bool(re.fullmatch(f"[{CJK}、,，]+", core))


def _split_affils(s: str) -> list[str]:
    """「「清華大學生命科學系 「台灣大學動物學系」→ 兩個單位；去掉上標符號。"""
    parts = re.split(f"\\s*[{_MARK}]+\\s*|\\s{{2,}}|(?<=[系所組])\\s+(?=[{CJK}])", s)
    return [C.clean_text(p) for p in (x.strip(" 0123456789?") for x in parts) if len(p) >= 3]


def _punct(s: str) -> str:
    """OCR 的半形標點：中文旁的 , ; : ? ! 改全形，中文括號內容改全形括號。"""
    s = re.sub(f"(?<=[{CJK}）」])\\s*,\\s*|\\s*,\\s*(?=[{CJK}（「])", "，", s)
    s = re.sub(f"(?<=[{CJK}])\\s*;\\s*", "；", s)
    s = re.sub(f"(?<=[{CJK}])\\s*:\\s*", "：", s)
    s = re.sub(f"(?<=[{CJK}])\\?", "？", s)
    s = re.sub(f"\\(([^()]*[{CJK}][^()]*)\\)", r"（\1）", s)
    return s


def _body(lines) -> str | None:
    """OCR 行 → 摘要。原檔每行之間都空一行，段落已看不出；以「。結尾的短行」當段落結尾。"""
    paras, cur, num = [], [], ""
    for ln in lines:
        # 條列編號「(1)」常被 OCR 拆成獨立一行：接到下一行開頭（新段落）
        if re.fullmatch(r"[(（]\d{1,2}[)）]", ln):
            if cur:
                paras.append(cur)
                cur = []
            num = ln
            continue
        if _is_noise(ln) or (C.is_pii_line(ln) and C.EMAIL.search(ln)):
            continue
        cur.append(num + ln)
        num = ""
        if ln.endswith(("。", ".")) and len(re.sub(r"\s", "", ln)) < 30:
            paras.append(cur)
            cur = []
    if cur:
        paras.append(cur)
    text = "\n".join(C.join_lines(p) for p in paras)
    return C.clean_abstract(_punct(text))


def _parse_head(lines):
    """題目／作者／單位／內文起點。"""
    keep = [k for k, x in enumerate(lines) if not _is_noise(x)]
    ls = [lines[k] for k in keep]
    i = 1
    title = [ls[0]]
    # 題目換行：下一行不是作者行、不含單位字樣、而且不長
    while i < len(ls) and len(title) < 3:
        nxt = ls[i + 1] if i + 1 < len(ls) else ""
        # 長題目的第二行（「之研究」「種內競爭」）也像作者行：後面緊接作者行時算題目
        tail = len(title[-1]) >= 18 and "、" not in ls[i] and len(ls[i]) <= 14 and \
            ("、" in nxt or _is_author_line(nxt))
        if tail or (not _is_author_line(ls[i]) and not _AFFIL.search(ls[i]) and len(ls[i]) <= 30):
            title.append(ls[i])
            i += 1
        else:
            break
    authors, affils = [], []
    if i < len(ls):
        a = ls[i]
        if _is_author_line(a):
            authors = [a]
            i += 1
        else:
            # 作者與單位在同一行：「薛攀文 中興大學動物學系」「謝伯娟、林曜松「、巫文隆? 「臺灣大學動物所」
            toks = a.split()
            for k in range(1, len(toks)):
                left, right = " ".join(toks[:k]), " ".join(toks[k:])
                if _is_author_line(left) and _AFFIL.search(right):
                    authors, affils = [left], _split_affils(right)
                    i += 1
                    break
    while i < len(ls) and _AFFIL.search(ls[i]) and len(ls[i]) <= 45:
        affils += _split_affils(ls[i])
        i += 1
    title_s = ""
    for t in title:
        title_s += ("" if re.search(f"[{CJK}）)]$", title_s) or not title_s else " ") + t
    auth = re.sub(f"[{_MARK}]", lambda m: "*" if m.group(0) in "*＊\"“”" else "",
                  authors[0].replace("?", "")) if authors else ""
    # 內文從原始行取（保留被當成雜點的條列編號「(1)」，交給 _body 處理）
    return title_s, auth, affils, lines[keep[i]:] if i < len(keep) else []


def _is_start(lines) -> bool:
    """摘要首頁：第一行是題目（短、沒有句讀），第二或第三行是作者行。"""
    ls = [x for x in lines if not _is_noise(x)]
    if not ls or len(ls[0]) > 40 or re.search(r"[，。,;；]$|^[(（]", ls[0]):
        return False
    return any(_is_author_line(x) or re.match(rf"^[{CJK}]{{2,4}}[、,]", x) for x in ls[1:4])


def _type(p: int) -> str:
    return "oral" if p - OFFSET <= LAST_ORAL else "poster"


def _session(p: int):
    book = p - OFFSET
    return _SESSION.get(book, "壁報展示" if book > LAST_ORAL else None)


def extract(cfg) -> list[dict]:
    if PROOFREAD:
        # 校對稿 p-NNN 的 NNN 是 PDF 頁；褪色頁（REPRINT）已在校對稿中依重打稿轉錄
        return proof.records(PROOF, FILE, type=_type, session=_session)
    if not CACHE.exists():
        build_cache(cfg)
    out = []
    for p in range(FIRST_ABS, LAST_ABS + 1):
        lines = _read(REPRINT.get(p, p))
        if p not in CONT:
            title, auth, affils, rest = _parse_head(lines)
            book = p - OFFSET
            out.append(C.record(
                type="oral" if book <= LAST_ORAL else "poster",
                session=_SESSION.get(book, "壁報展示" if book > LAST_ORAL else None),
                title=C.clean_title(_punct(title)), authors=C.split_authors(auth) if auth else [],
                affiliations=affils, file=FILE, page=p, _body=rest,
            ))
        else:
            out[-1]["_body"] += lines
    for r in out:
        r["abstract"] = _body(r.pop("_body"))
    return out


if __name__ == "__main__":
    # python3 -m abec.sources.y1998 [--force]：重建快取（人工判讀頁不動）
    print(build_cache(config.load(), force="--force" in sys.argv))
