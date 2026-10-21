"""2011：口頭與壁報的日期、時段、場地（補 y2011.py 的論文集沒有的資訊）。

來源：舊筆電資料/各屆動物行為研討會資料-非雲端/2011動物行為研討會宣讀場地總覽.pdf
（Word 轉出，25 頁，有文字層）。版面：
  p1–2   大會議程（1/17–1/18，含開幕演說、專題演講時段）
  p3–4   專題演講（時間、講題、講者，地點：文薈樓 B1 會場）、論壇
  p5–6   論文宣讀場地總覽：每個 Session 一張格子表（時段 × 會場），格內只有編號
  p7–16  論文宣讀議程（明細）：「_Session I (A2 會場) 主題一、行為生態學(OA)」之下
         每篇一行「10:20-10:35  OA-01  題目  作者」
  p17–18 林務局計畫成果發表（OK，A1 會場）：格子表＋明細
  p19–   壁報展示（PA–PH，只有編號、題目、作者；沒有場地與時段）

取捨：
  * 口頭（OA–OH）以「明細」為準：明細的編號與題目一起列出，和論文集／主總表的編號一致；
    格子表有抄錯（Session I 的 OB-04/05、OB-12/13、OB-15/16 位置互換，OA-02 時段重複），
    兩者不一致時只在 conflicts() 中列出。
  * 林務局（OK）相反：明細是依編號排序後套上固定時段欄（OK-01…15 依序），時段不可信；
    以格子表為準（格子表 13:20 起的下午場也與大會議程的林務局時段一致）。
  * 壁報：議程上只有「1/17 17:00-18:00 壁報展示及評分」，沒有場地；全部給這個時段。
  * 有幾處日期印成「2010 年」（1/17、1/18 星期一、星期二），實為 2011 年。

專題演講沒有編號，另由 keynotes() 回傳（講題、講者、時段、地點）。
"""

from __future__ import annotations

import re

from . import common as C

YEAR = 2011
FILE = "2011動物行為研討會宣讀場地總覽.pdf"

DAY1, DAY2 = "2011-01-17", "2011-01-18"
POSTER_TIME = "17:00-18:00"

_DATE = re.compile(r"20(?:10|11)\s*年\s*01\s*月\s*(\d{2})\s*日")
_TIME = r"(\d{1,2})\s*[:：]\s*(\d{2})"
_ROW = re.compile(rf"^\s*{_TIME}\s*[-~–]\s*:?\s*{_TIME}\s+((?:O[A-K]-\d{{2}}|-)(?:\s+(?:O[A-K]-\d{{2}}|-))*)\s*$")
_DETAIL = re.compile(rf"^\s*(?:{_TIME})?\s*[-~–]?\s*:?\s*{_TIME}\s+(O[A-K]-\d{{2}})\b")
_SESSION_HEAD = re.compile(r"^_Session\s+(\S+)\s*\(\s*([AB]\d)\s*會場\)")
_GRID_HEAD = re.compile(r"^\s*Session\s+([IVⅠⅡⅢⅣⅤ]+)\s*$")
_ROMAN = {"Ⅰ": "I", "Ⅱ": "II", "Ⅲ": "III", "Ⅳ": "IV", "Ⅴ": "V"}
_POSTER = re.compile(r"^\s*(P[A-K]-\d{2})\b")


def _hm(h, m) -> str:
    return f"{int(h):02d}:{m}"


def _roman(s: str) -> str:
    return _ROMAN.get(s, s)


def _lines(cfg) -> list[str]:
    path = C.raw_old_laptop(cfg) / "各屆動物行為研討會資料-非雲端" / FILE
    return "\n".join(C.pdf_pages(path, layout=True)).split("\n")


def _day(dd: str) -> str:
    return f"2011-01-{dd}"


def _grid(lines) -> dict[str, dict]:
    """格子表（論文宣讀場地總覽、林務局場地表）：編號依欄位 x 位置對到會場。"""
    out = {}
    day, sess, rooms = None, None, []
    for i, ln in enumerate(lines):
        if "論文宣讀議程" in ln:            # 明細開始；格子表到此為止（林務局另外處理）
            day = sess = None
            rooms = []
            continue
        m = _DATE.search(ln)
        if m:
            day = _day(m.group(1))
        m = _GRID_HEAD.match(ln)
        if m:
            sess = "Session " + _roman(m.group(1))
            rooms = []
            continue
        if sess and not rooms and re.match(r"^\s*([AB]\d\s+)+[AB]\d\s*$", ln):
            rooms = [(mm.start(), mm.group(0)) for mm in re.finditer(r"[AB]\d", ln)]
            continue
        m = _ROW.match(ln)
        if m and sess and rooms:
            t = f"{_hm(m.group(1), m.group(2))}-{_hm(m.group(3), m.group(4))}"
            for mm in re.finditer(r"O[A-K]-\d{2}", ln):
                x = mm.start()
                room = min(rooms, key=lambda r: abs(r[0] - x))[1]
                out.setdefault(mm.group(0), {"day": day, "time": t, "room": room, "session": sess})
    # 林務局：三欄（上午、下午、下午）並排，「10:20~10:40  OK-01  13:20~13:40  OK-06 …」
    in_ok = False
    for ln in lines:
        if "林務局計畫成果發表議程" in ln:
            in_ok = True
            continue
        if in_ok and ln.strip().startswith("主持人"):
            break
        if in_ok:
            for mm in re.finditer(rf"{_TIME}\s*~\s*{_TIME}\s+(OK-\d{{2}})", ln):
                t = f"{_hm(mm.group(1), mm.group(2))}-{_hm(mm.group(3), mm.group(4))}"
                out[mm.group(5)] = {"day": DAY1, "time": t, "room": "A1", "session": "林務局計畫成果發表"}
    return out


def _detail(lines) -> dict[str, dict]:
    """論文宣讀議程（明細）：每篇一行，含時段與編號。"""
    out = {}
    day, sess, room = None, None, None
    started, last = False, None
    for ln in lines:
        if "論文宣讀議程" in ln:
            started = True
        if "林務局計畫成果發表議程" in ln:
            break
        if not started:
            continue
        m = _DATE.search(ln)
        if m:
            day = _day(m.group(1))
        m = _SESSION_HEAD.match(ln)
        if m:
            sess, room = "Session " + _roman(m.group(1)), m.group(2)
            continue
        m = _DETAIL.match(ln)
        if m and sess:
            code = m.group(5)
            if m.group(1):
                t = f"{_hm(m.group(1), m.group(2))}-{_hm(m.group(3), m.group(4))}"
            else:
                # 「0-16:35  OG-05」：開始時間被截掉，以結束時間往前推 15 分鐘
                h, mi = int(m.group(3)), int(m.group(4)) - 15
                if mi < 0:
                    h, mi = h - 1, mi + 60
                t = f"{h:02d}:{mi:02d}-{_hm(m.group(3), m.group(4))}"
            prev = out.get(last) if last else None
            if prev and prev["time"] == t and prev["room"] == room:
                # 「10:50-11:05 OA-02」與前一篇同時段（抄錯）：順延 15 分鐘
                h, mi = map(int, t.split("-")[1].split(":"))
                h2, mi2 = (h, mi + 15) if mi + 15 < 60 else (h + 1, mi - 45)
                t = f"{h:02d}:{mi:02d}-{h2:02d}:{mi2:02d}"
            out[code] = {"day": day, "time": t, "room": room, "session": sess}
            last = code
    return out


def _posters(lines) -> dict[str, dict]:
    """壁報清單。各組以「PB：主題二、…」開頭；編號字首與組別不符時（PB 組內印成「PE-03」，
    實為 PB-03）改用組別字首。"""
    out = {}
    started, group = False, None
    for ln in lines:
        if ln.strip() == "壁報展示":
            started = True
        if not started:
            continue
        m = re.match(r"^\s*(P[A-K])\s*[:：]", ln)
        if m:
            group = m.group(1)
            continue
        m = _POSTER.match(ln)
        if m:
            code = m.group(1)
            if group and code[:2] != group:
                code = group + code[2:]
            out.setdefault(code, {"day": DAY1, "time": POSTER_TIME, "room": None, "session": "壁報展示"})
    return out


def schedule(cfg) -> dict[str, dict]:
    """{編號: {"day", "time", "room", "session"}}；session 是時段場次（Session I–V、
    林務局計畫成果發表、壁報展示），不是主題組別（組別在 y2011 的 session）。"""
    lines = _lines(cfg)
    grid, detail = _grid(lines), _detail(lines)
    out = {}
    for code, v in grid.items():
        if code.startswith("OK"):
            out[code] = v
    for code, v in detail.items():
        if not code.startswith("OK"):
            out[code] = v
    for code, v in grid.items():
        out.setdefault(code, v)
    out.update({k: v for k, v in _posters(lines).items() if k not in out})
    return dict(sorted(out.items()))


def conflicts(cfg) -> list[tuple[str, dict, dict]]:
    """格子表與明細不一致的口頭編號：[(編號, 明細, 格子表)]。"""
    lines = _lines(cfg)
    grid, detail = _grid(lines), _detail(lines)
    return [(c, detail[c], grid.get(c)) for c in sorted(detail)
            if not c.startswith("OK") and detail[c] != grid.get(c)]


def keynotes(cfg) -> list[dict]:
    """開幕演說與專題演講（沒有編號）。取自大會議程與專題演講頁。"""
    return [
        {"kind": "開幕演說", "title": "台灣鳥類研究的回顧與展望", "speaker": "劉小如",
         "day": DAY1, "time": "09:10-10:00", "room": "雅音樓"},
        {"kind": "專題演講", "title": "海洋保育的國際趨勢", "speaker": "邵廣昭",
         "affil": "中央研究院", "day": DAY1, "time": "10:20-11:10", "room": "文薈樓 B1 會場"},
        {"kind": "專題演講", "title": "雜食性齧齒目動物的食性轉換及其在食物網中的角色", "speaker": "李佩珍",
         "affil": "國立台灣師範大學生命科學系", "day": DAY1, "time": "11:20-12:10", "room": "文薈樓 B1 會場"},
        {"kind": "專題演講", "title": "可持續發展的適應式 3E", "speaker": "鄭先祐",
         "affil": "國立臺南大學生態科學與技術學系", "day": DAY1, "time": "13:00-13:50", "room": "文薈樓 B1 會場"},
        {"kind": "專題演講", "title": "綠色大學的願景與發展趨勢", "speaker": "葉欣誠",
         "affil": "國立台灣師範大學環境教育研究所", "day": DAY2, "time": "09:20-10:10", "room": "文薈樓 B1 會場"},
    ]
