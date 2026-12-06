"""研究單位：把各篇的單位文字對應到「機構」（大學、研究院、政府機關……），供網站的研究單位頁使用。

輸入：每篇的 affiliations（2009 年後多數年份有逐筆單位）或 affiliation（以「、」分隔的單位文字）。
輸出：
  每篇加上 institutions（機構代碼清單，依出現順序、不重複）
  data/institutions.json：機構清單（名稱、類型、篇數、年份、常見系所）

對應原則：
  - 去掉括號內的英文全名或地址，只看中文；全英文的單位用 EN_RULES 對應。
  - 改名或改制的單位併為同一機構，名稱用現名並在 aliases 記錄舊名
    （例如 嘉義技術學院→嘉義大學、特有生物研究保育中心→生物多樣性研究所、林務局→林業及自然保育署）。
  - 對不到規則的單位：若像是一個機構名稱（含 大學／學院／中學／協會／公司…）就以去掉系所後的名稱自成一個機構；
    其他保留原文、類型記為「其他」。
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

# (正規表示式, 機構名稱, 類型)。順序重要：越具體的放越前面。
RULES: list[tuple[str, str, str]] = [
    # 研究機構
    (r"中央研究院|中研院|中央研究所|中央研究動物|Academia ?Sinica", "中央研究院", "研究機構"),
    (r"工業技術研究院|工研院", "工業技術研究院", "研究機構"),
    (r"國家理論科學研究中心|National Center for Theoretical Sciences", "國家理論科學研究中心", "研究機構"),
    (r"臺灣生物多樣性資訊機構|TaiBIF", "臺灣生物多樣性資訊機構（TaiBIF）", "研究機構"),
    (r"海洋科技研究中心|國家海洋研究院|國家實驗研究院|Taiwan Ocean Research Institute|National Applied Research Laboratories",
     "國家實驗研究院等國家研究機構", "研究機構"),
    (r"特有生物研究保育中心|特有生物(?:保育)?(?:研究)?(?:保育)?中心|特生中心|生物多樣性研究所(?!.*大學)|Endemic Species Research Institute|Taiwan Biodiversity Research Institute",
     "農業部生物多樣性研究所（原特有生物研究保育中心）", "研究機構"),
    (r"林業試驗所|林試所|Forestry Research Institute", "林業試驗所", "研究機構"),
    (r"水產試驗所|水試所|Fisheries Research Institute", "水產試驗所", "研究機構"),
    (r"農業試驗所|農試所", "農業試驗所", "研究機構"),
    (r"畜產試驗所|畜試所|種畜繁殖場", "畜產試驗所", "研究機構"),
    (r"家畜衛生試驗所|獸醫研究所", "獸醫研究所（原家畜衛生試驗所）", "研究機構"),
    (r"藥物毒物試驗所|農業藥物", "農業藥物試驗所", "研究機構"),
    (r"國家衛生研究院|國衛院", "國家衛生研究院", "研究機構"),
    # 博物館、動物園
    (r"海洋生物博物館|海生館|National Museum of Marine Biology", "國立海洋生物博物館", "博物館與動物園"),
    (r"自然科學博物?館|科博館|科博綰|National Museum of Natural Science", "國立自然科學博物館", "博物館與動物園"),
    (r"臺灣博物館|台灣博物館", "國立臺灣博物館", "博物館與動物園"),
    (r"臺北[市巿]立動物園|台北[市巿]立動物園|臺北動物園|木柵動物園|Taipei Zoo", "臺北市立動物園", "博物館與動物園"),
    (r"壽山動物園|新竹市立動物園|六福村", "其他動物園", "博物館與動物園"),
    # 政府機關
    (r"林業及自然保育署|林保署|林務局|林區管理處|Forestry Bureau|Forestry and Nature Conservation Agency",
     "農業部林業及自然保育署（原林務局）", "政府機關"),
    (r"([^\s、，,]{2,6}國家公園)", None, "政府機關"),
    (r"海洋保育署|海保署", "海洋委員會海洋保育署", "政府機關"),
    (r"環境部|環保署|環境保護署", "環境部（原環保署）", "政府機關"),
    (r"營建署", "內政部營建署", "政府機關"),
    (r"野生動物急救站", "野生動物急救站", "政府機關"),
    (r"國家科學委員會|國科會|國家科學及技術委員會", "國家科學及技術委員會（原國科會）", "政府機關"),
    (r"水利署|水資源局", "經濟部水利署", "政府機關"),
    (r"([^\s、，,]{2,12}風景區管理處)", None, "政府機關"),
    (r"公路總局|公路局", "交通部公路局", "政府機關"),
    (r"農業委員會|農委會|農業部|Council of Agriculture", "農業部（原農委會）", "政府機關"),
    (r"([^\s、，,]{2,6}(?:鄉|鎮|市|區)公所)", None, "政府機關"),
    (r"([^\s、，,]{2,4}(?:縣|市)政府)", None, "政府機關"),
    # 大學：舊名、簡稱、改制
    (r"嘉義技術學院|嘉義師範學院|嘉義師院|嘉義農專|嘉義大學", "嘉義大學", "大學"),
    (r"屏東技術學院|屏東農專|屏東科技大學|屏科大", "屏東科技大學", "大學"),
    (r"花蓮教育大學|花蓮師範學院|花蓮師院", "花蓮教育大學（今併入東華大學）", "大學"),
    (r"臺中師範學院|臺中教育大學|台中教育大學", "臺中教育大學", "大學"),
    (r"屏東師範學院|屏東教育大學|屏東大學", "屏東大學", "大學"),
    (r"臺南師範學院|臺南大學|台南大學", "臺南大學", "大學"),
    (r"臺東師範學院|臺東大學|台東大學", "臺東大學", "大學"),
    (r"新竹教育大學|新竹師範學院", "新竹教育大學（今併入清華大學）", "大學"),
    (r"臺北市立教育大學|臺北市立大學|台北市立大學", "臺北市立大學", "大學"),
    (r"臺北教育大學|臺北師範學院", "臺北教育大學", "大學"),
    (r"嘉南藥理(?:科技)?大學|嘉南藥理學院|^南藥理大學", "嘉南藥理大學", "大學"),
    (r"中國文化大學|文化大學", "中國文化大學", "大學"),
    (r"^輔大|輔仁大學", "輔仁大學", "大學"),
    (r"^清大", "清華大學", "大學"),
    (r"^東海(?=[一-鿿]{1,8}系)", "東海大學", "大學"),
    (r"^師大", "臺灣師範大學", "大學"),
    (r"^屏技|^屏科", "屏東科技大學", "大學"),
    (r"崑山科大|崑山科技大學", "崑山科技大學", "大學"),
    (r"彰化師範[大人]學|彰師大|^彰師範大學", "彰化師範大學", "大學"),
    (r"[高髙]雄師範大學|高師大|^高師範大學", "高雄師範大學", "大學"),
    (r"高雄醫學大學|高雄醫學院|高學醫學大學|高醫|Kaohsiung Medical University", "高雄醫學大學", "大學"),
    (r"National ?Pingtung ?University ?of ?Science ?and ?Technology", "屏東科技大學", "大學"),
    (r"National Chiayi University", "嘉義大學", "大學"),
    (r"National Ilan University|National Yilan University", "宜蘭大學", "大學"),
    (r"National University of Tainan", "臺南大學", "大學"),
    (r"Chinese Culture University", "中國文化大學", "大學"),
    (r"Providence University", "靜宜大學", "大學"),
    (r"臺灣海洋大學|台灣海洋大學|海洋大學|National Taiwan Ocean University", "臺灣海洋大學", "大學"),
    (r"臺灣師範大學|台灣師範大學|臺灣師大|台灣師大|^師範大學|^灣師範大學|^台帥範大學|臺師大|National Taiwan Normal University", "臺灣師範大學", "大學"),
    (r"臺灣大學|台灣大學|臺大|台大|^灣大學|National Taiwan University(?! of)", "臺灣大學", "大學"),
    (r"中興大學|^中興(?=[一-鿿]{1,8}系)|National Chung[- ]Hsing University", "中興大學", "大學"),
    (r"東海大學|^[凍束]海大學|Tunghai University", "東海大學", "大學"),
    (r"中山大學|National Sun Yat-sen University", "中山大學", "大學"),
    (r"成功大學|^成大|National Cheng Kung University", "成功大學", "大學"),
    (r"清華大學|National Tsing Hua University", "清華大學", "大學"),
    (r"東華大學|^凍華大學|National Dong Hwa University", "東華大學", "大學"),
    (r"([^\s、，,]{2,8}(?:專科學校|專校))", None, "大學"),
    # 同一所學校的不同寫法
    (r"聯美國(?:民)?小", "雲林縣聯美國小", "中小學"),
    (r"慶應(?:義塾)?大學", "慶應義塾大學", "國外"),
    (r"盧比安[納那]大學", "斯洛維尼亞盧比安納大學", "國外"),
    (r"斯洛維尼亞(?:科學與藝術|藝術與科學)研究中心", "斯洛維尼亞科學與藝術研究中心", "國外"),
    # 國外機構（中文名稱）：保留機構名稱，類型記為「國外」
    (r"((?:中國|印尼|斯洛維尼亞(?:國家)?)科學院|東京大學|京都大學|九州大學|筑波大學|長崎大學|琉球大學|韓國?梨花女子大學|韓國全北大學|"
     r"德州農工大學|德州理工大學|加州大學|夏威夷大學|奧勒岡州立大學|芝加哥大學|北英屬哥倫比亞大學|哥倫比亞大學|紐約城市學院|"
     r"北京師範大學|南京師範大學|海南師範大學|貴州師範大學|上海東華師範大學|復旦大學|四川農業大學|華南理工大學|"
     r"新加坡(?:國立)?大學|南非大學|墨爾本大學|倫敦大學|斯德哥爾摩大學|科隆大學|陶格夫匹爾斯大學|民答那峨大學|尼泊爾農林大學|泰國清邁大學|"
     r"斯洛維尼亞[^\s、，,]{2,12}中心|法國國家農藝及食品科學研究中心|泰國 ?Sakaerat ?環境研究中心|"
     r"匈牙利自然史博物館|斯圖加特自然史博物館|瑞典自然史博物館|帛琉國家博物館|浙江自然博物館|獨立行政法人水產綜合研究中心)", None, "國外"),
    # 中學
    (r"([^\s、，,]{2,10}(?:高級中學|高中|國民中學|國中|國民小學|國小|中學|小學))", None, "中小學"),
]

EN_ONLY = re.compile(r"^[\x00-\x7f]+$")
UNIV = re.compile(r"([一-鿿]{2,8}?(?:科技大學|醫學大學|師範大學|教育大學|大學|技術學院|醫學院|學院))")
ORG_HINT = re.compile(r"(鳥會|委員會|協會|學會|基金會|研究會|研究群|合作社|生態館|保育聯盟|聯盟|促進會|工作室|公司|顧問|股份|事務所|醫院|中心|研究室|博物館|動物園|農場|保護區)")
COMPANY = re.compile(r"(公司|顧問|股份|事務所|工作室)")
NGO = re.compile(r"(鳥會|協會|學會|基金會|研究會|研究群|合作社|聯盟|促進會|Network)")
FOREIGN = re.compile(r"(University|Institute|College|Museum|Japan|China|USA|U\.S\.A|Malaysia|Australia|Germany|France|Kingdom|Canada|Indonesia|Kenya|Netherlands|Philippine|Korea|Africa|Thailand|Vietnam|Singapore|日本|美國|中國大陸|馬來西亞|香港|澳洲|德國|英國|加拿大|大陸)", re.I)
TW_HINT = re.compile(r"Taiwan|Taipei|Taichung|Tainan|Kaohsiung|Hualien|Chiayi|Pingtung|Keelung|Hsinchu|Taoyuan|Yilan|Taitung|Nantou", re.I)
DEPT = re.compile(r"([一-鿿]{1,16}(?:學系|系|研究所|所|學院|中心|學程|組|科|室))$")


def _clean(s: str) -> str:
    s = s.replace("硏", "研")  # 相容字
    s = re.sub(r"[（(][^（）()]*[）)]", "", s)  # 括號內英文全名、地址
    s = re.sub(r"^(?:國立|私立|臺灣省立|台灣省立|市立|行政院|\d+\s*)", "", s.strip())
    return s.strip(" ，,。;；:：")


def _dept(d: str) -> str | None:
    """系所名稱：去掉上級機關前綴，統一常見簡稱"""
    d = re.sub(r"^(?:行政院)?(?:農業委員會|農委會|農業部)", "", d)
    d = re.sub(r"^(?:大學|學院)", "", d)
    d = re.sub(r"系所$", "系", d)
    return d or None


def _split(p: dict) -> list[str]:
    if p.get("affiliations"):
        return [a for a in p["affiliations"] if a]
    raw = p.get("affiliation") or ""
    return [a for a in re.split(r"[、；;／/]|\s{2,}", raw) if a.strip()]


def classify(unit: str) -> tuple[str, str, str | None] | None:
    """單位文字 → (機構名稱, 類型, 系所)。無法辨識時回傳 None。"""
    s = _clean(unit)
    if not s:
        return None
    for pat, name, kind in RULES:
        m = re.search(pat, s, re.I) or re.search(pat, unit, re.I)
        if m:
            inst = name or m.group(1)
            rest = s.replace(m.group(0), "", 1) if name is None or m.group(0) in s else s
            dept = DEPT.search(rest)
            d = _dept(dept.group(1)) if dept else None
            return inst, kind, (d if d and d != inst else None)
    if EN_ONLY.match(s):
        if FOREIGN.search(s) and not TW_HINT.search(s):
            return "國外機構", "國外", None
        return None
    if FOREIGN.search(s) and not re.search(r"臺灣|台灣", s):
        return "國外機構", "國外", None
    m = UNIV.search(s)
    if m:
        inst = m.group(1)
        dept = DEPT.search(s[m.end():])
        return inst, "大學", _dept(dept.group(1)) if dept else None
    m = ORG_HINT.search(s)
    if m:
        inst = s[: m.end()]
        kind = "企業" if COMPANY.search(inst) else "民間團體" if NGO.search(inst) else "其他"
        return inst, kind, None
    return None


def _fold(s: str) -> str:
    """「台灣」「台北」等地名、校名的「台」視為「臺」的比對鍵（同 normalize.tai_to_tai；「台塑」不動）。
    單位名稱依原文保留兩種寫法，只在比對、合併、計算代碼時折疊。"""
    for w in ("台灣", "台北", "台中", "台南", "台東", "台大", "台師大", "台江"):
        s = s.replace(w, "臺" + w[1:])
    return s


def _classify_orig(unit: str) -> tuple[str, str, str | None] | None:
    """以折疊後的文字比對（規則多寫成「臺」），機構、系所名稱若原文就有，改回原文寫法。"""
    r = classify(_fold(unit))
    if not r:
        return None
    inst, kind, dept = r
    def back(name: str | None) -> str | None:
        if not name:
            return name
        i = _fold(unit).find(name)
        return unit[i:i + len(name)] if i >= 0 else name
    return back(inst), kind, back(dept)


def run(records: list[dict]) -> tuple[list[dict], dict]:
    # 同一機構以「台」「臺」折疊後的名稱合併；顯示名稱取原文中最常見的寫法（2026-12 起單位名稱依原文用法）
    names: dict[str, dict] = {}
    unknown = Counter()
    for p in records:
        ids = []
        for unit in _split(p):
            r = _classify_orig(unit)
            if not r:
                unknown[_clean(unit)] += 1
                continue
            inst, kind, dept = r
            key = _fold(inst)
            e = names.setdefault(key, {"type": kind, "papers": [], "spell": Counter(), "depts": Counter(),
                                       "dept_spell": {}, "raw": Counter()})
            e["spell"][inst] += 1
            if key not in ids:
                ids.append(key)
                e["papers"].append(p["id"])
            if dept:
                e["depts"][_fold(dept)] += 1
                e["dept_spell"].setdefault(_fold(dept), Counter())[dept] += 1
            e["raw"][_clean(unit)] += 1
        p["institutions"] = ids
    # 代碼：以折疊後的名稱（「臺」）計算，網址穩定（同名機構永遠同一代碼）
    pick = lambda c: max(c.items(), key=lambda kv: (kv[1], "臺" in kv[0]))[0]
    out = []
    for key, e in names.items():
        years = sorted({int(pid[:4]) for pid in e["papers"]})
        out.append({
            "id": "", "_key": key,
            "name": pick(e["spell"]), "type": e["type"], "count": len(e["papers"]),
            "first": years[0], "last": years[-1], "years": len(years),
            "depts": [[pick(e["dept_spell"][d]), n] for d, n in e["depts"].most_common(8)],
            "papers": e["papers"],
        })
    out.sort(key=lambda x: (-x["count"], x["name"]))
    import hashlib
    for x in out:
        x["id"] = "i" + hashlib.sha1(x.pop("_key").encode("utf-8")).hexdigest()[:6]
    idmap = {_fold(x["name"]): x["id"] for x in out}
    for p in records:
        p["institutions"] = [idmap[n] for n in p["institutions"]]
    covered = sum(1 for p in records if p["institutions"])
    stat = {"institutions": len(out), "papers_with_institution": covered,
            "unknown_units": sum(unknown.values()), "unknown_top": unknown.most_common(40)}
    return out, stat
