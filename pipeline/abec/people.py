"""研究者整理（D2，第一版）：把同一人的不同寫法合併成一個研究者。

合併規則（保守，寧可少合）：
1. 姓名完全相同（已經過相容字、異體字正規化）。
2. 英文名忽略大小寫、空白、連字號與姓名順序（「Yu-Che Lin」＝「Lin Yu-Che」＝「Yuche Lin」＝「Yu Che Lin」）。
3. 中英文名對應：原稿同時列出中英文作者、且人數相同時，依順序配對；同一個英文名
   至少兩篇對到同一個中文名才採用。
4. 只差一個字的中文名：差的那個字屬於已知的異體字或 OCR 易混字組（例如蕎／喬／橋、
   騏／麒／騎、溫／温），而且兩者有共同合作者，才合併；其餘只列入待審清單，不合併。
   （同一實驗室常有名字相近的不同人，例如邱郁文與邱品文，所以不能只看共同合作者。）
   姓也可以是異體字（鍾／鐘）。
5. 人工確認的合併：corrections/people_merge.tsv（同音字、誤字，且共同作者重疊、年份相近）。
   只合併「人」，各篇作者欄仍保留原稿寫法；研究者頁的名稱取最常見的寫法。

輸出：每位作者加上 pid；data/people.json；data/review/people_merge.csv。
"""

from __future__ import annotations

from pathlib import Path

import hashlib
import re
from collections import Counter, defaultdict

from . import normalize as N

CJK = re.compile(r"[㐀-鿿]")

# 已知的異體字、簡繁與 OCR 易混字組（同一組內的字視為可能同一人）
CONFUSABLE = ["蕎喬橋僑", "騏麒騎", "温溫", "维維", "徳德", "岐歧", "銓詮", "姍珊", "穎潁頴", "群羣",
              "峰峯", "線綫", "裡裏", "眾衆", "為爲", "研硏", "鎮鎭", "真眞", "清淸", "青靑", "值値",
              "傑杰", "台臺", "啟啓", "鍾鐘", "强強", "曉晓", "穗穂", "崑昆", "濬浚"]
_CONF = {c: i for i, grp in enumerate(CONFUSABLE) for c in grp}


def confusable(a: str, b: str) -> bool:
    return a in _CONF and _CONF.get(a) == _CONF.get(b)


def en_key(name: str) -> str:
    toks = re.sub(r"[.\-‐‑’']", "", name.lower()).split()
    return "en:" + " ".join(sorted(toks))


def base_key(name: str) -> str:
    name = name.strip()
    if CJK.search(name):
        return "zh:" + re.sub(r"\s+", "", name)
    return en_key(name)


class UF:
    def __init__(self):
        self.p: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: str, b: str):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def run(records: list[dict]) -> tuple[list[dict], list[dict], dict]:
    uf = UF()
    names: dict[str, Counter] = defaultdict(Counter)       # key → 寫法次數
    coauth: dict[str, set] = defaultdict(set)               # key → 合作者 key
    for r in records:
        keys = []
        for a in r.get("authors") or []:
            if not a.get("name"):
                continue
            k = base_key(a["name"])
            names[k][a["name"]] += 1
            uf.find(k)
            keys.append(k)
        for k in keys:
            coauth[k].update(x for x in keys if x != k)

    # 3. 中英文對應
    pairs: Counter = Counter()
    for r in records:
        zh, en = r.get("authors") or [], r.get("authors_en") or []
        if zh and en and len(zh) == len(en):
            for a, b in zip(zh, en):
                if CJK.search(a.get("name", "")) and b.get("name") and not CJK.search(b["name"]):
                    pairs[(base_key(a["name"]), en_key(b["name"]))] += 1
    best_for_en: dict[str, tuple[str, int]] = {}
    for (z, e), c in pairs.items():
        if c > best_for_en.get(e, ("", 0))[1]:
            best_for_en[e] = (z, c)
    zh_en = 0
    for e, (z, c) in best_for_en.items():
        if c >= 2 and e in names:
            uf.union(z, e)
            zh_en += 1

    # 3b. 人工整理的英中姓名對照（corrections/name_en.tsv）
    dic = Path(__file__).resolve().parents[2] / "corrections" / "name_en.tsv"
    if dic.exists():
        for ln in dic.read_text(encoding="utf-8").splitlines()[1:]:
            cols = ln.split("\t")
            if len(cols) >= 2:
                e, z = en_key(cols[0]), base_key(cols[1])
                if e in names and z in names:
                    uf.union(z, e)
                    zh_en += 1

    # 2b. 英文名只差空格或連字號（「Yu Che Lin」＝「Yu-Che Lin」）：姓氏取第一個或最後一個字，
    #     其餘併成名字，任一種組合相同就合併
    variants: dict[str, list[str]] = defaultdict(list)
    for k in names:
        if not k.startswith("en:"):
            continue
        for n in names[k]:
            toks = re.sub(r"[.’']", "", n.lower()).replace("-", " ").replace("‐", " ").split()
            if len(toks) < 2:
                continue
            for sur, given in ((toks[-1], toks[:-1]), (toks[0], toks[1:])):
                variants[sur + "|" + "".join(given)].append(k)
    en_compact = 0
    for ks in variants.values():
        for k in ks[1:]:
            if uf.find(k) != uf.find(ks[0]):
                uf.union(ks[0], k)
                en_compact += 1

    # 3c. 人工確認的合併（corrections/people_merge.tsv；多為同音字、誤字，且共同作者重疊）
    pm = Path(__file__).resolve().parents[2] / "corrections" / "people_merge.tsv"
    manual = 0
    if pm.exists():
        for ln in pm.read_text(encoding="utf-8").splitlines()[1:]:
            cols = ln.split("\t")
            if len(cols) >= 2:
                a, b = base_key(cols[0]), base_key(cols[1])
                if a in names and b in names:
                    uf.union(a, b)
                    manual += 1

    # 4. 只差一字的中文名
    review = []
    zh_keys = [k for k in names if k.startswith("zh:")]
    by_shape: dict[tuple, list[str]] = defaultdict(list)
    for k in zh_keys:
        n = k[3:]
        if 2 <= len(n) <= 4:
            for i in range(len(n)):
                by_shape[(len(n), i, n[:i] + "＊" + n[i + 1:])].append(k)
    seen = set()
    for (_, i, shape), ks in by_shape.items():
        if len(ks) < 2:
            continue
        for a in ks:
            for b in ks:
                if a >= b or (a, b) in seen:
                    continue
                seen.add((a, b))
                shared = (coauth[a] & coauth[b]) - {a, b}
                conf = confusable(a[3:][i], b[3:][i])
                if i == 0 and not conf:
                    continue  # 姓不同不比（異體字的姓，例如鍾／鐘，才比）
                merge = len(shared) >= 1 and conf
                if merge:
                    uf.union(a, b)
                if not shared and not confusable(a[3:][i], b[3:][i]):
                    continue  # 沒有任何關聯的相似姓名不列入待審（多半是不同人）
                review.append({
                    "name_a": a[3:], "count_a": sum(names[a].values()),
                    "name_b": b[3:], "count_b": sum(names[b].values()),
                    "shared_coauthors": len(shared),
                    "decision": "合併" if merge else "未合併（待審）",
                })

    # 研究者清單
    groups: dict[str, list[str]] = defaultdict(list)
    for k in names:
        groups[uf.find(k)].append(k)
    pid_of: dict[str, str] = {}
    people: dict[str, dict] = {}
    for root, ks in groups.items():
        allnames = Counter()
        for k in ks:
            allnames.update(names[k])
        zh = [n for n, _ in allnames.most_common() if CJK.search(n)]
        en = [n for n, _ in allnames.most_common() if not CJK.search(n)]
        display = zh[0] if zh else en[0]
        pid = "p" + hashlib.sha1(("|".join(sorted(ks))).encode()).hexdigest()[:8]
        for k in ks:
            pid_of[k] = pid
        people[pid] = {"id": pid, "name": display, "name_en": en[0] if en and zh else None,
                       "aliases": [n for n in allnames if n not in (display, en[0] if en else None)],
                       "papers": [], "years": [], "coauthors": Counter(), "taxa": Counter(),
                       "topics": Counter(), "affiliations": Counter()}

    for r in records:
        pids = []
        for a in r.get("authors") or []:
            if a.get("name"):
                a["pid"] = pid_of[base_key(a["name"])]
                pids.append(a["pid"])
        for pid in dict.fromkeys(pids):
            p = people[pid]
            p["papers"].append(r["id"])
            p["years"].append(r["year"])
            p["coauthors"].update(x for x in set(pids) if x != pid)
            if r.get("taxa_primary"):
                p["taxa"][r["taxa_primary"]] += 1
            if r.get("topic"):
                p["topics"][r["topic"]] += 1
            if r.get("affiliation"):
                p["affiliations"][r["affiliation"].split("、")[0]] += 1

    out = []
    for p in people.values():
        if not p["papers"]:
            continue
        out.append({
            "id": p["id"], "name": p["name"], "name_en": p["name_en"], "aliases": p["aliases"],
            "count": len(p["papers"]), "first": min(p["years"]), "last": max(p["years"]),
            "papers": p["papers"],
            "coauthors": [[c, n] for c, n in p["coauthors"].most_common(30)],
            "taxa": [[t, n] for t, n in p["taxa"].most_common(4)],
            "topics": [[t, n] for t, n in p["topics"].most_common(4)],
            "affiliations": [a for a, _ in p["affiliations"].most_common(3)],
        })
    out.sort(key=lambda p: (-p["count"], p["name"]))
    stats = {"name_forms": len(names), "people": len(out), "zh_en_links": zh_en,
             "en_compact": en_compact, "manual": manual,
             "one_char_merged": sum(1 for x in review if x["decision"] == "合併"),
             "one_char_pending": sum(1 for x in review if x["decision"] != "合併")}
    return out, review, stats
