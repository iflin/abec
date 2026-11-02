"""屆次資料：日期、地點、名稱、主辦單位、座標、投稿篇數。

來源：主總表的「總表」與「各屆投稿篇數」工作表、ABE_舉辦地點、ABE_舉辦時間、
舊網站地圖（legacy/gmap/gmap.js）的座標。2018 之後的屆次另外補上。
屆次編號依「1993 年為第四屆」推算（1990 為第一屆），屬推測值，標記為待確認。
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import openpyxl

from . import normalize as N


def _rows(path: Path, sheet: str | None = None):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else "" for h in next(it)]
    for row in it:
        if row and row[0] is not None:
            yield dict(zip(header, row))


def _num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _clean(v):
    if v is None:
        return None
    s = str(v).strip()
    if s in ("", "-", "NA", "None"):
        return None
    t, _ = N.text(s)
    return t


def _coords(js_path: Path) -> dict[int, tuple[float, float]]:
    s = js_path.read_text(encoding="utf-8")
    out = {}
    for lat, lng, years in re.findall(
            r'"lat":\s*([\d.]+),\s*"lng":\s*([\d.]+)\s*},\s*map: map,\s*"City_county":\s*"[^"]+",'
            r'\s*"Site":\s*"[^"]+",\s*"Year":\s*"([^"]+)"', s):
        for y in re.findall(r"\d{4}", years):
            out[int(y)] = (float(lat), float(lng))
    return out


# 2018 之後的屆次（主總表之後才有的資料）。2019–2024 依大會網站、手冊與新聞稿（data/extra/web_2019_2025.md）；
# 座標為會場所在校區的約略位置。
LATER = {
    2018: {"city": "新竹市", "site": "清華大學", "dates": ["2018-01-22", "2018-01-23"]},
    2019: {"city": "臺北市", "site": "臺灣大學", "dates": ["2019-01-21", "2019-01-22"],
           "name": "2019動物行為暨生態研討會", "organizer": "臺灣大學生態學與演化生物學研究所",
           "co_organizers": "指導：農委會林務局；協辦：特有生物研究保育中心", "coords": (25.0174, 121.5397)},
    2020: {"city": "澎湖縣", "site": "澎湖科技大學", "dates": ["2020-01-14", "2020-01-15"],
           "name": "2020動物行為與生態學研討會", "organizer": "澎湖科技大學水產養殖系",
           "co_organizers": "指導：農委會林務局；協辦：臺灣生命大百科、海洋生物博物館、海洋國家公園管理處、水產試驗所",
           "coords": (23.5762, 119.5780), "note": "大會主題：生態永續發展。另辦生態展覽解說，邀請澎湖地區民眾與中小學生參與"},
    2021: {"city": "臺南市", "site": "臺南大學", "dates": ["2021-01-25", "2021-01-26"],
           "name": "2021動物行為、生態暨環境教育研討會", "organizer": "臺南大學生態暨環境資源學系、台灣獼猴共存推廣協會",
           "co_organizers": "指導：農委會林務局；協辦：台江國家公園、壽山國家自然公園、特有生物研究保育中心",
           "coords": (22.9840, 120.2059), "mode": "線上",
           "note": "原訂在臺南大學府城校區舉行，因國內出現本土 COVID-19 病例，臨時改為線上同步研討會"},
    2022: {"city": "臺東縣", "site": "臺東大學", "dates": ["2022-01-18", "2022-01-19"],
           "name": "2022動物行為暨生態學國際學術研討會", "organizer": "臺東大學生命科學系",
           "co_organizers": "指導：農委會林務局；籌辦：科技部生命科學推動中心、特有生物研究保育中心",
           "coords": (22.7408, 121.1458), "mode": "大部分線上",
           "note": "因 Omicron 疫情約九成場次改為線上，開幕與主講在臺東大學國際會議廳"},
    2023: {"city": "臺中市", "site": "東海大學", "dates": ["2023-01-16", "2023-01-17"],
           "name": "2023動物行為暨生態研討會", "organizer": "東海大學生命科學系、東海大學生態與環境中心",
           "coords": (24.1806, 120.6009)},
    2024: {"city": "臺北市", "site": "中央研究院", "dates": ["2024-01-22", "2024-01-23", "2024-01-24"],
           "name": "2024動物行為暨生態研討會", "organizer": "中央研究院生物多樣性研究中心",
           "co_organizers": "協辦：中華民國自然生態保育協會、農業部林業及自然保育署", "coords": (25.0410, 121.6134)},
    2025: {"city": None, "site": None, "dates": [], "held": False,
           "note": "查無舉辦紀錄：2024 年為第 35 屆、2026 年為第 36 屆，屆次連號，推斷未舉辦（未找到正式說明）"},
    2026: {"city": "臺北市", "site": "臺灣師範大學", "dates": ["2026-01-26", "2026-01-27"],
           "name": "2026動物行為暨生態研討會", "organizer": "臺灣師範大學生命科學專業學院",
           "coords": (25.0261, 121.5253),
           "note": "座標暫用臺師大校本部，會場可能在公館分部，待確認"},
}


# 屆名更正（依原稿封面）：舉辦地點名稱表的寫法有誤時在這裡覆寫
NAME_FIX = {
    1997: "1997年動物行為及生態暨兩棲爬行動物保育研討會",  # 表中誤植「研紂會」
    1998: "1998年動物行為暨生態研討會",  # 大會手冊及論文摘要封面
}


def _edition(y: int) -> int | None:
    """屆次：1990 年起每年一屆（1993＝第四屆）；2025 年未舉辦，2026 年為第 36 屆。"""
    if y < 1990 or y == 2025:
        return None
    return y - 1989 if y <= 2024 else y - 1990


def load(master_path: Path, venues_path: Path, dates_path: Path, legacy_js: Path) -> list[dict]:
    meta = {_num(r["年份"]): r for r in _rows(master_path, "總表") if _num(r.get("年份"))}
    counts = {_num(r["年"]): r for r in _rows(master_path, "各屆投稿篇數") if _num(r.get("年"))}
    venues = {_num(r["Year"]): r for r in _rows(venues_path) if _num(r.get("Year"))}
    dates = {_num(r["Year"]): r for r in _rows(dates_path) if _num(r.get("Year"))}
    coords = _coords(legacy_js)

    years = sorted(set(venues) | set(LATER))
    out = []
    for y in years:
        v, m, d, c = venues.get(y, {}), meta.get(y, {}), dates.get(y, {}), counts.get(y, {})
        site = _clean(v.get("Site"))
        if site is None and y not in LATER:
            continue  # 1987–1992 沒有資料
        day_list = []
        if _num(d.get("Month")) and _num(d.get("Date_ini")):
            mo, d0 = _num(d["Month"]), _num(d["Date_ini"])
            d1 = _num(d.get("Date_end")) or d0
            day_list = [dt.date(y, mo, x).isoformat() for x in range(d0, d1 + 1)]
        later = LATER.get(y, {})
        rec = {
            "year": y,
            "edition": _edition(y),
            "edition_note": "1986 為「野生動物保育研討會」（第零屆）" if y == 1986
            else "依大會網站或手冊" if y >= 2019 else "依 1993＝第四屆推算，待確認",
            "name": NAME_FIX.get(y) or _clean(v.get("Conference_name")) or later.get("name"),
            "dates": day_list or later.get("dates", []),
            "city": _clean(v.get("City_county")) or later.get("city"),
            "site": site or later.get("site"),
            "organizer": _clean(v.get("Organizer")) or _clean(m.get("主辦單位")) or later.get("organizer"),
            "co_organizers": _clean(m.get("協辦單位")) or later.get("co_organizers"),
            "special_sessions": _clean(m.get("特別議程")),
            "coords": list(coords.get(y) or later.get("coords") or []) or None,
            "expected_counts": {
                "oral": _num(c.get("口頭報告")), "poster": _num(c.get("海報")),
                "keynote": _num(c.get("專題演講")), "total": _num(c.get("總計")),
            } if c else None,
            "note": later.get("note"),
            "mode": later.get("mode", "實體"),
            "held": later.get("held", True),
        }
        out.append(rec)
    return out
