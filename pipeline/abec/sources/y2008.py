"""2008：大會手冊（議程與各篇題目、作者；沒有摘要、沒有單位）。

來源（兩份都是同一本手冊的 300 dpi 黑白掃描，沒有文字層）：
  A  舊筆電資料/各屆動物行為研討會資料-非雲端/掃描資料/2008.pdf（28 頁，完整）
       p1 封面（主辦、協辦、補助單位、時間、地點）  p2 空白  p3 大會議程（兩天）
       p4 資料袋內容物  p5–14 論文宣讀（口頭）  p15–26 壁報展示
       p27–28 AP-57、AP-58 的摘要頁（夾在手冊最後；只有這兩篇有摘要，不取）
  B  各屆動物行為研討會資料-2/2008/2008-議程表-所有題目.pdf（24 頁）
       = A 的 p3–26（頁序略不同、少了封面與兩頁摘要），是另一次掃描。
以 A 為準；B 只用來交叉核對 OCR（兩次掃描的 OCR 結果不同處，人工看圖確認後寫進 FIX）。

OCR：macOS Vision（VNRecognizeTextRequest，zh-Hant + en-US，不做語言校正），
比 tesseract chi_tra 準確得多。結果（每個文字框的 x, y, w, h, 文字）快取在
data/extra/ocr2008/a300/p-NN.vision.tsv（B 在 b300/）；快取不存在時才重新轉圖與 OCR。

版面：
  口頭：「Session AI：族群、族群生態與保育（第一演講廳）」之下，每篇
        「10:00  A-01  中文題目 / 英文題目（可無）/ 作者（*＝報告者）」。
        時段標題「10:00~12:00」，日期標題「2008年1月28日」（OCR 不穩定，日期改由頁序決定：
        p5–p11 上半為 1/28，p11「2008年1月29日」之後為 1/29）。
        作者行比題目續行縮排約 0.02 頁寬：以內容明顯是作者的行（中文姓名清單或含 *）定出
        每篇的縮排門檻；少數縮排相同的篇以 TITLE_LINES 指定題目行數。原稿只印開始時間，
        time 以每篇 15 分鐘補上結束時間。篇可以跨頁（BP-29）。
  壁報：「壁報展示I A、D、E組（風雨走廊）」1/28 10:00–16:00；
        「壁報展示II B、C組（風雨走廊）」1/29 09:30–14:00；組別標題「A. 族群、族群生態與保育」，
        每篇「AP-01 題目 / 英文題目 / 作者」。
  專題演講兩場與「視覺生態學」workshop 在 p3 大會議程與 p13，另外整理。

session 給學科組別（與主總表一致，如「行為生態」）；額外鍵 slot（場次，如 "AI"、"BIII"、
"壁報展示I"）、day、time、room。
A-16 原稿註明「取消報告」，仍輸出並標 cancelled_in_source（無作者）。
作者欄的「（為原CP-03）」改為 flags 的 code_changed_from:CP-03（CP-07、EP-08、AP-56 三篇）。
OCR 錯字以 FIX（頁, 原字串 → 正確字串）修正，皆已對照掃描圖；原稿本身的錯字（「千擾」
「Copschus」「Speices」）照錄。
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from . import common as C
from .. import config

YEAR = 2008
ABSTRACT_LEVEL = "none"
STAR = "presenter"
# 不先以編號對應：專題演講與 workshop 沒有編號，reparse 的編號鍵會把 None 與主總表的
# 「Ｗ示範與實作」都視為空字串而誤配；另有三篇改過編號（CP-07＝原 CP-03 等）。以題目對應即可全部對上。
MATCH_BY_CODE = False

FILE = "2008.pdf"
DAY1, DAY2 = "2008-01-28", "2008-01-29"
CJK = C.CJK

GROUPS = {"A": "族群、族群生態與保育", "B": "行為生態", "C": "生物親緣地理學", "D": "生理生態",
          "E": "植物與動物交互作用"}
POSTER_SLOT = {"A": ("壁報展示I", DAY1, "10:00-16:00"), "D": ("壁報展示I", DAY1, "10:00-16:00"),
               "E": ("壁報展示I", DAY1, "10:00-16:00"), "B": ("壁報展示II", DAY2, "09:30-14:00"),
               "C": ("壁報展示II", DAY2, "09:30-14:00")}
POSTER_ROOM = "風雨走廊"
ROMAN = ["I", "II", "III", "IV", "V", "VI"]

# 場次標題中的會場。OCR 常把「第二」認成「第三」、「會議室」認成「食議室」；原稿只有第一、第二演講廳與 4 樓會議室
_ROOMS = (("第一", "第一演講廳"), ("第二", "第二演講廳"), ("第三", "第二演講廳"), ("4樓", "4樓會議室"))

# 人工看圖確認的 OCR 修正：{(頁, 原 OCR 片段): 正確文字}，只在該頁內取代。
FIX: dict[tuple[int, str], str] = {
    (5, "石鳋"): "石（魚賓）",
    (5, "鐘豐昌"): "鐘豊昌",          # ⿰魚賓，Big5 沒有此字；寫法同主總表
    (16, "石鱝"): "石（魚賓）",
    (6, "海䐁"): "海豚",
    (6, "辦識"): "辨識",
    (7, "張伊釣"): "張伊鈞",
    (7, "之分類研"): "之分類研究",      # 換行後的「究」OCR 漏掉
    (8, "dear-enemy•"): "dear-enemy·",
    (8, "Hungl*"): "Hung1*",           # 上標單位編號 1
    (9, "温泉"): "溫泉",
    (10, "張相恰"): "張相怡",
    (10, "莊慶違"): "莊慶達",
    (10, "牧口 祐也"): "牧口祐也",
    (11, "黑邊鰝"): "黑邊鰏",
    (12, "洪明住"): "洪明仕",
    (12, "密源"): "蜜源",
    (14, "Brin Chen"): "Erin Chen",
    (14, "鳥頻"): "鳥類",
    (14, "種問"): "種間",
    (14, "蝶頻"): "蝶類",
    (15, "1-Hsun"): "I-Hsun",
    (15, "tberculata"): "tuberculata",
    (18, "曾建瑋"): "曾建璋",
    (21, "戴士恩“"): "戴士恩*",
    (21, "曾翌碩水"): "曾翌碩*",
    (22, "Thripidae）. 林孟"): "Thripidae）.",
    (22, "穎*、楊恩誠"): "林孟穎*、楊恩誠",
    (24, "蚗蛛"): "蜘蛛",
    (13, "鉤吻鮭放流"): "鈎吻鮭放流",
    (13, "Birgus Latro"): "Birgus latro",
    (25, "鳯蝶"): "鳳蝶",
    (25, "MCIR"): "MC1R",
    (23, "結網性蛛"): "結網性蜘蛛",
    (21, "Leucocephalus"): "leucocephalus",
    (19, "比較 The"): "比較",
    (19, "recorded of embryo"): "The recorded of embryo",
    (6, "Sousa Chinensis"): "Sousa chinensis",
    (6, "Black-naped Tem "): "Black-naped Tern ",
    (6, "Roseate Temn"): "Roseate Tern",
    (6, "dougalllt"): "dougallii",
    (9, "stress Proteins"): "stress proteins",
    (15, "bagwors"): "bagworms",
    (16, "Northem"): "Northern",
    (17, "越南 蛛"): "越南蜘蛛",
    (17, "Dirodon"): "Dinodon",
    (21, "kikuchit"): "kikuchii",
    (18, "mnetamorphosis"): "metamorphosis",
    (18, "limonocharis"): "limnocharis",
    (19, "wildife"): "wildlife",
    (20, "fortnei"): "fortunei",
    (21, "鐘國仁"): "鍾國仁",
    (21, "zo llingeriana"): "zollingeriana",
    (22, "：of Pseudodiaptomus"): "of Pseudodiaptomus",
    (23, "Bulophidae"): "Eulophidae",
    (23, "結網性 蛛"): "結網性蜘蛛",
    (24, "longhored"): "longhorned",
    (26, "on Lineage"): "on lineage",
    (25, "Primary B-Proteobacterial"): "Primary β-Proteobacterial",
    # 原稿是破折號，OCR 認成「一」
    (16, "動態一東方"): "動態-東方",
    (17, "缺口一臺灣"): "缺口-臺灣", (17, "缺口一台灣"): "缺口-台灣",
    (23, "比較研究一"): "比較研究-", (23, "比較研究—"): "比較研究-",
    (19, "錯誤一多"): "錯誤-多",
    (20, "？一蝌蚪"): "？-蝌蚪",
    (26, "閘明"): "闡明",
}

# 原稿英文作者之間只以空白分隔（沒有逗號）時，人工斷開：{編號: [作者, ...]}（* 照原稿）
AUTHOR_SPLIT: dict[str, list[str]] = {
    "C-04": ["Chung-Yu Tang*", "Chaolun Allen Chen"],
    "C-05": ["Ming-Che Yang*", "Sakanan Plathong", "Hui Huang", "Suharsono", "Inayat Hakim", "Hwey-Lian Hsieh",
             "Chang-Po Chen", "Chaolun Allen Chen"],
    "D-01": ["Ho-Chang Chen*", "J.-Cheng Kuo", "I.-Jiunn Cheng"],
    "D-04": ["Jiaho Shiu*", "Chih-Yung Chiou", "Jih-Tern Wang", "Chaolun Allen Chen"],
    "B-15": ["J. S. Hwang*", "A. V. Makrushin", "V. R. Alekseev"],   # 原稿「Hwang, J. S.*, Makrushin, A. V. and …」
    "BP-06": ["Mahjoub M.-S.*", "C.-H. Wu", "S. Souissi", "F.-H. Nan", "J.-S. Hwang"],
    "BP-07": ["Dur Gael*", "Jiang-Shiou Hwang", "Sami Souissi", "Francois Schmitt", "Shin-Hong Cheng"],
}

# 題目與作者縮排相同、無法以縮排分辨時，指定題目行數：{編號: 行數}（不含編號所在行之前）
TITLE_LINES: dict[str, int] = {"CP-07": 2, "C-06": 4, "BP-17": 2, "AP-25": 3}

# 取消報告
CANCELLED = {"A-16"}

_JXA = r"""
ObjC.import('Vision'); ObjC.import('Foundation');
function run(argv) {
  for (var k = 0; k < argv.length; k++) {
    var req = $.VNRecognizeTextRequest.alloc.init;
    req.recognitionLevel = 0;
    req.recognitionLanguages = $(["zh-Hant", "en-US"]);
    req.usesLanguageCorrection = false;
    var h = $.VNImageRequestHandler.alloc.initWithURLOptions($.NSURL.fileURLWithPath(argv[k]), $({}));
    h.performRequestsError($([req]), null);
    var res = req.results, lines = [];
    for (var i = 0; i < res.count; i++) {
      var o = res.objectAtIndex(i), b = o.boundingBox;
      lines.push([b.origin.x.toFixed(4), (1 - b.origin.y - b.size.height).toFixed(4), b.size.width.toFixed(4),
                  b.size.height.toFixed(4), o.topCandidates(1).objectAtIndex(0).string.js].join("\t"));
    }
    $(lines.join("\n")).writeToFileAtomicallyEncodingError(argv[k].replace(/\.png$/, ".vision.tsv"), true, 4, null);
  }
  return "ok";
}
"""


# ---------- OCR 快取 ----------

def cache_dir(cfg) -> Path:
    return config.path(cfg["output"]["dir"]) / "extra" / "ocr2008"


def source_pdf(cfg, which="A") -> Path:
    if which == "A":
        return C.raw_old_laptop(cfg) / "各屆動物行為研討會資料-非雲端" / "掃描資料" / FILE
    return C.raw_main(cfg) / "2008" / "2008-議程表-所有題目.pdf"


def _ensure_ocr(cfg, which="A") -> Path:
    d = cache_dir(cfg) / ("a300" if which == "A" else "b300")
    if not list(d.glob("p-*.vision.tsv")):
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", str(source_pdf(cfg, which)), str(d / "p")], check=True)
        js = d / "_ocr.js"
        js.write_text(_JXA, encoding="utf-8")
        subprocess.run(["osascript", "-l", "JavaScript", str(js), *map(str, sorted(d.glob("p-*.png")))], check=True)
    return d


def page_lines(cfg, page: int, which="A") -> list[dict]:
    """一頁的 OCR 文字，依 y 合併成行：[{"y", "x", "text", "boxes"}]。"""
    d = _ensure_ocr(cfg, which)
    boxes = []
    for ln in (d / f"p-{page:02d}.vision.tsv").read_text(encoding="utf-8").splitlines():
        x, y, w, h, t = ln.split("\t", 4)
        for (pg, a), b in FIX.items():
            if pg == page and which == "A":
                t = t.replace(a, b)
        if _NOISE.match(t):        # 掃描污點：「；」「-」「'」
            continue
        boxes.append((float(x), float(y), float(w), float(h), t))
    boxes.sort(key=lambda b: b[1] + b[3] / 2)
    rows = []
    for b in boxes:
        c = b[1] + b[3] / 2
        if rows and abs(rows[-1]["y"] - c) < 0.006:
            rows[-1]["boxes"].append(b)
        else:
            rows.append({"y": c, "boxes": [b]})
    for r in rows:
        r["boxes"].sort()
        r["x"] = r["boxes"][0][0]
        r["text"] = " ".join(b[4].strip() for b in r["boxes"] if b[4].strip())
    return [r for r in rows if r["text"]]


# ---------- 解析 ----------

_CODE = re.compile(r"^(?:(\d{1,2})\s*[:：.]\s*(\d{2})\s*[.'’]?\s*)?([A-E])(P?)\s*[-－]\s*(\d{2})\s*[.。]?\s*(.*)$")
_SESSION = re.compile(r"^Session\s*([A-F])", re.I)  # 「Session EI」常被認成 FI
_TIMEBLOCK = re.compile(r"^(\d{1,2}:\d{2})\s*[~～-]\s*(\d{1,2}:\d{2})$")
_POSTER_GROUP = re.compile(r"^([A-E])\s*[.．]\s*" + f"[{CJK}]")
_NOISE = re.compile(r"^[\s'’‘`•·.,，。:：;；|\-–_~*]*$")


def _is_cjk_line(s):
    return bool(re.search(f"[{CJK}]", s))


def _split_mixed(t: str) -> tuple[str, str]:
    """一行中英混合的題目：「安氏偽鏢水蚤…研究 Effects of UV on…」、「Integration of experience effects 經驗效應的整合」。"""
    m = re.match(rf"^(.*[{CJK}）)])\s+([A-Z][A-Za-z].*)$", t)
    if m and not _is_cjk_line(m.group(2)) and len(m.group(2)) > 8:
        return m.group(1), m.group(2)
    m = re.match(rf"^([A-Za-z][^{CJK}]+?)\s+([{CJK}].*)$", t)
    if m and len(m.group(1)) > 15:
        return m.group(2), m.group(1)
    return t, ""


def _authors(code, text) -> list[dict]:
    if code in AUTHOR_SPLIT:
        text = ", ".join(AUTHOR_SPLIT[code])
    t = text.replace("’", "*").replace("'", "*")
    t = re.sub(r"\band\b", ",", t)
    t = re.sub(r"\*\s*(?=[^\s,，、;；])", "*, ", t)        # 「陳昱儒*郭曉薇」
    out = C.split_authors(t)
    for a in out:
        a["name"] = re.sub(r"[\s•·.．]+$", "", re.sub(r"^[•·.．\s]+", "", a["name"]))
        a["affil"] = []
    return [a for a in out if re.search(rf"[A-Za-z{CJK}]", a["name"])]


def _finish(cur, out):
    if not cur:
        return
    zh, en = [], []
    for t in cur["title_lines"]:
        if _is_cjk_line(t):
            a, b = _split_mixed(t)
            zh.append(a)
            if b:
                en.append(b)
        else:
            en.append(t)
    title_zh = C.join_lines(zh).replace("\n", "")
    title_en = C.join_lines(en).replace("\n", " ")
    flags = []
    title = title_zh or title_en
    title_en = title_en if title_zh else None
    if cur["code"] in CANCELLED:
        flags.append("cancelled_in_source")
    text = ""
    for ln in cur["author_lines"]:
        # 跨行的姓名（「上」／「田宏」）：前一行不以分隔符號結尾時直接相連
        if text and re.search(f"[{CJK}]$", text) and re.match(f"[{CJK}]", ln):
            text += ln
        else:
            text += (" " if text else "") + ln
    m = re.search(r"[（(]為原\s*([A-E]P?-\d{2})\s*[)）]", text)
    if m:
        # 「（為原CP-03）」：改過編號
        flags.append(f"code_changed_from:{m.group(1)}")
        text = text[:m.start()] + text[m.end():]
    authors = _authors(cur["code"], text.replace("，", ", "))
    rec = C.record(code=cur["code"], type=cur["type"], session=GROUPS[cur["code"][0]],
                   title=C.clean_title(title), title_en=C.clean_title(title_en) if title_en else None,
                   authors=authors, file=FILE, page=cur["page"], flags=flags)
    rec.update(slot=cur["slot"], day=cur["day"], time=cur["time"], room=cur["room"])
    out.append(rec)


_NAME_LIST = re.compile(rf"^[{CJK}]{{2,4}}[*＊“”\s]*(?:[、，,]\s*[{CJK}]{{2,4}}[*＊“”\s]*)*$")


def _is_author_text(t: str) -> bool:
    """內容上明顯是作者行：中文姓名清單，或含報告者星號。"""
    t = t.strip(" .．•")
    return bool(_NAME_LIST.match(t)) or ("*" in t and not re.search(r"[A-Za-z]{3,}\s+(?:of|the|in|and)\s", t))


def _author_xs(rows, page) -> list[tuple[float, float]]:
    """以內容認定的作者行 (y, x)。同一頁上下兩段的左緣可能不同（p21），門檻取最近的作者行。"""
    lo, hi = (0.25, 0.36) if page <= 14 else (0.20, 0.30)
    return [(r["y"], r["x"]) for r in rows if lo <= r["x"] <= hi and _is_author_text(r["text"])
            and not re.fullmatch(f"[{CJK}]{{2,4}}", r["text"].strip())
            and not _CODE.match(r["text"].strip(" '’•·"))]


def _indent_threshold(axs, y, page) -> float:
    """作者縮排門檻：下方最近一個作者行（通常就是本篇的作者）的起點 x 往左 0.009 頁寬
    （題目續行約在其左側 0.02 處）。"""
    if not axs:
        return 0.305 if page <= 14 else 0.25
    below = [a for a in axs if a[0] >= y - 0.002]
    return min(below or axs, key=lambda a: abs(a[0] - y))[1] - 0.009


def _author_row(r) -> str:
    """作者行：同一行裡相隔較遠的文字框是不同作者（原稿只以空白分隔），以逗號接起。"""
    out, prev = "", None
    for b in r["boxes"]:
        t = b[4].strip()
        if prev is not None:
            out += ", " if b[0] - (prev[0] + prev[2]) > 0.02 else " "
        out += t
        prev = b
    return out


def _parse(cfg) -> list[dict]:
    out = []
    cur = None
    day, slot, room = DAY1, None, None
    counts: dict[str, int] = {}
    for page in range(5, 27):
        rows = page_lines(cfg, page)
        axs = _author_xs(rows, page)
        for r in rows:
            t = r["text"].strip(" '’•·")
            if _NOISE.match(t) or re.match(r"^(論文發表議程|論文宣讀|壁報展示)$", t):
                continue
            if re.match(r"^2008", t):
                # 口頭第二天從 p11 中段的「2008年1月29日」開始（OCR 常認不出日期，改看位置）
                if 11 <= page <= 14 and (page > 11 or r["y"] > 0.3):
                    day = DAY2
                continue
            if _TIMEBLOCK.match(t.replace(" ", "")):
                continue
            # 場次標題
            m = _SESSION.match(t.replace(" ", ""))
            if m and page <= 14:
                _finish(cur, out)
                cur = None
                g = m.group(1).upper().replace("F", "E")
                if "CI" in t.replace(" ", "")[:12] and "DI" in t.replace(" ", ""):
                    g = "CD"
                for k in g:
                    counts[k] = counts.get(k, 0) + 1
                slot = {k: k + ROMAN[counts[k] - 1] for k in g}
                room = next((v for k, v in _ROOMS if k in t), None)
                continue
            if re.match(r"^壁報展[示宗]", t):
                _finish(cur, out)
                cur = None
                day = DAY2 if re.search(r"B\s*[、,]\s*C", t) else DAY1
                continue
            if _POSTER_GROUP.match(t) and page >= 15 and len(t) < 20:
                _finish(cur, out)
                cur = None
                continue
            if t.startswith("「視覺生態學」") or t.startswith("時間 講題"):
                _finish(cur, out)
                cur = None
                slot = None
                continue
            m = _CODE.match(t)
            if m:
                _finish(cur, out)
                hh, mm, g, p, n, rest = m.groups()
                code = f"{g}{p}-{n}"
                if p:
                    sl, dy, tm = POSTER_SLOT[g]
                    cur = {"code": code, "type": "poster", "slot": sl, "day": dy, "time": tm, "room": POSTER_ROOM}
                else:
                    # 口頭每篇 15 分鐘；原稿只印開始時間
                    tm = f"{int(hh):02d}:{mm}-{int(hh) + (int(mm) + 15) // 60:02d}:{(int(mm) + 15) % 60:02d}" if hh else None
                    s = slot.get(g) if isinstance(slot, dict) else None
                    cur = {"code": code, "type": "oral", "slot": s, "day": day, "time": tm, "room": room}
                cur.update(page=page, title_lines=[], author_lines=[])
                if rest:
                    cur["title_lines"].append(rest)
                continue
            if not cur:
                continue
            m16 = re.match(r"^[（(]\s*([A-E]-\d{2})\s*[「『](.+?)[」』]\s*取消報告", t)
            if m16:
                # 「（A-16「次生天然林…」取消報告）」：保留這篇，標記取消
                _finish(cur, out)
                cur = dict(cur, code=m16.group(1), time=None, title_lines=[m16.group(2)], author_lines=[], page=page)
                continue
            # 題目最後一行與作者在同一行（「… Shimen Reservoir   黃督耀*、姜鈴」）：拆成兩行
            bs = r["boxes"]
            for k in range(1, len(bs)):
                tail = " ".join(b[4] for b in bs[k:]).strip(" •·")
                if bs[k][0] - (bs[k - 1][0] + bs[k - 1][2]) > 0.02 and _NAME_LIST.match(tail) \
                        and not cur["author_lines"]:
                    cur["title_lines"].append(" ".join(b[4] for b in bs[:k]))
                    r = dict(r, boxes=bs[k:], x=bs[k][0], text=tail)
                    t = tail
                    break
            else:
                m2 = re.match(rf"^(.*[A-Za-z.）)])\s*[•·]?\s*([{CJK}]{{2,4}}\*.*)$", t)
                if m2 and _NAME_LIST.match(m2.group(2)) and not cur["author_lines"]:
                    cur["title_lines"].append(m2.group(1))
                    t = m2.group(2)
                    r = dict(r, text=t, x=1.0)
            # 題目 / 作者：作者行比題目續行多縮排約 0.02 頁寬（門檻每頁另算）
            if cur["code"] in TITLE_LINES:
                if len(cur["title_lines"]) < TITLE_LINES[cur["code"]]:
                    cur["title_lines"].append(t)
                else:
                    cur["author_lines"].append(_author_row(r))
                continue
            single = bool(re.fullmatch(f"[{CJK}]{{2,4}}", t))   # 「之研究」「黃博森」：只能看縮排
            thr = _indent_threshold(axs, r["y"], page)
            if cur["author_lines"] or r["x"] > thr or (_is_author_text(t) and not single):
                cur["author_lines"].append(_author_row(r))
            else:
                cur["title_lines"].append(t)
        # 跨頁的篇（BP-29 的英文題目與作者在下一頁頂端）：不在頁尾結束
    _finish(cur, out)
    return out


def keynotes() -> list[dict]:
    """專題演講兩場（大會議程 p3）。"""
    return [
        C.record(type="keynote", session="專題演講", title="2010生物多樣性總目標與生物多樣性行動計畫",
                 authors=[{"name": "李玲玲", "affil": [1], "presenter": True}],
                 affiliations=["台灣大學生態學與演化生物學研究所"], file=FILE, page=3)
        | {"slot": "專題演講（一）", "day": DAY1, "time": "08:50-09:30", "room": "海洋廳"},
        C.record(type="keynote", session="專題演講", title="曼妙的跨界共舞-由蟲癭談起",
                 authors=[{"name": "楊曼妙", "affil": [1], "presenter": True}],
                 affiliations=["國立中興大學昆蟲學系"], file=FILE, page=3)
        | {"slot": "專題演講（二）", "day": DAY2, "time": "08:50-09:30", "room": "海洋廳"},
    ]


# 「視覺生態學」workshop（p13；1/29 12:00–14:00，第一演講廳）
WORKSHOP = [
    ("12:00-12:03", "簡介本次workshop的目的及內容", ["焦傳金"]),
    ("12:05-12:20", "研究視覺生理的兩項工具：顯微分光光譜儀及電視網膜圖的使用", ["嚴宏洋"]),
    ("12:20-12:35", "動物看到了啥麼顏色？", ["楊恩誠"]),
    ("12:35-12:50", "動物顏色視覺能力之量化及視覺生態野外研究實務", ["卓逸民"]),
    ("12:50-13:05", "模擬蜜蜂色彩視覺影像系統的設計原理與應用", ["焦傳金"]),
    ("13:05-13:35", "Panel discussion（綜合討論）", ["嚴宏洋", "楊恩誠", "卓逸民", "焦傳金"]),
    ("13:35-14:00", "電視網膜圖", ["鍾文松"]),
    ("13:35-14:00", "反射光譜儀", ["吳文彥"]),
    ("13:35-14:00", "蜜蜂色彩視覺影像系統", ["焦傳金"]),
    ("13:35-14:00", "量化晝夜色彩對比實做", ["莊智元"]),
]


def workshop() -> list[dict]:
    out = []
    for tm, title, names in WORKSHOP:
        r = C.record(type="oral", session="視覺生態學 workshop", title=title,
                     authors=[{"name": n, "affil": [], "presenter": True} for n in names], file=FILE, page=13)
        r.update(slot="視覺生態學 workshop" + ("（示範與實做）" if tm == "13:35-14:00" else ""),
                 day=DAY2, time=tm, room="第一演講廳")
        out.append(r)
    return out


def extract(cfg) -> list[dict]:
    return keynotes() + _parse(cfg) + workshop()
