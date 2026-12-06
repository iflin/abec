"""以第二、第三個名錄交叉驗證分類群：TaiCOL 判定的分類群，是否與 TBN、GBIF 一致。

驗證對象：pipeline/abec/taxa.py 實際用來判斷分類群的名稱
  1. 中文名對照表（names.tsv，來自 TaiCOL 物種檔案）在題目、物種欄位、關鍵字中比到的名稱
  2. paper_taxa.tsv 中物種欄位與題目學名對到 TaiCOL 的名稱（match_taicol.py 當初以 TaiCOL API 比對，含模糊比對）

驗證來源
  - TBN 台灣生物多樣性網絡（農業部生物多樣性研究所）taxon API v2.6：https://www.tbn.org.tw/data/api/v26
    以「原文名稱」（中文名或學名）查詢；TBN 物種名以 TaiCOL 為骨幹，但名稱檢索、別名與類群標籤是 TBN 自己的。
  - GBIF Backbone Taxonomy（全球生物多樣性資訊機構）species/match API：https://techdocs.gbif.org/en/openapi/v1/species
    以學名查詢（中文名用 TaiCOL 對到的學名），分類階層獨立於 TaiCOL。

輸出：data/extra/species/checklist/verify.tsv
  kind, name, taicol_group, taicol_sci, tbn_group, tbn_name, gbif_group, gbif_name, verdict
  verdict：agree（另兩個來源至少一個找得到且都一致）、conflict（找得到的來源都與 TaiCOL 不同）、
           mixed（兩個來源意見不同）、unverified（兩個都查不到）
原始回應快取在 data/extra/species/checklist/cache/{tbn,gbif}/，重跑不重查。

用法：python3 pipeline/tools/verify_taxa_groups.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import ssl
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "pipeline"))
from abec import taxa  # noqa: E402

DIR = REPO / "data" / "extra" / "species" / "checklist"
CACHE = DIR / "cache"
OUT = DIR / "verify.tsv"
MIN_INTERVAL = 0.4
UA = "abec-taxa-check/1.0 (research database; contact via project maintainers)"

GBIF_FISH = {"Actinopterygii", "Actinopteri", "Elasmobranchii", "Chondrichthyes", "Holocephali", "Myxini",
             "Petromyzonti", "Cephalaspidomorphi", "Sarcopterygii", "Dipneusti", "Coelacanthi", "Cladistia"}
GBIF_REPTILE = {"Reptilia", "Squamata", "Testudines", "Crocodylia"}
GBIF_ALGAE = {"Ochrophyta", "Bacillariophyta", "Haptophyta", "Cryptophyta", "Myzozoa", "Miozoa", "Cryptista"}

_last: dict[str, float] = {}


def _ssl_ctx() -> ssl.SSLContext:
    """python.org 版 Python 在 macOS 上可能沒有 CA 憑證；依序嘗試 certifi、系統憑證檔（同 match_taicol.py）。"""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    for fn in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
        if Path(fn).exists():
            return ssl.create_default_context(cafile=fn)
    return ssl.create_default_context()


SSL_CTX = _ssl_ctx()


def fetch(service: str, url: str) -> dict | None:
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    f = CACHE / service / f"{key}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))["body"]
    wait = MIN_INTERVAL - (time.time() - _last.get(service, 0))
    if wait > 0:
        time.sleep(wait)
    body = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=40, context=SSL_CTX) as r:
                body = json.loads(r.read().decode("utf-8"))
            break
        except Exception as e:  # 暫時錯誤重試
            print(f"  {service} 重試 {attempt + 1}：{e}", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    _last[service] = time.time()
    if body is None:
        return None
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"url": url, "fetched": time.strftime("%Y-%m-%d"), "body": body}, ensure_ascii=False), encoding="utf-8")
    return body


def gbif_group(d: dict) -> str | None:
    k, ph, c = d.get("kingdom") or "", d.get("phylum") or "", d.get("class") or ""
    if d.get("rank") in ("KINGDOM", "PHYLUM") or not ph:
        return None  # 只比到界或門（名稱沒對到），不足以判斷
    if k == "Plantae":
        return "plant"
    if k == "Animalia":
        if c == "Aves":
            return "bird"
        if c == "Mammalia":
            return "mammal"
        if c in GBIF_REPTILE:
            return "reptile"
        if c == "Amphibia":
            return "amphibian"
        if c in GBIF_FISH:
            return "fish"
        if c == "Insecta":
            return "insect"
        if ph == "Chordata" and not c:
            return None
        return "invertebrate"
    if k == "Chromista":
        return "plant" if ph in GBIF_ALGAE else "other"
    return "other" if k and k != "incertae sedis" else None


def gbif(sci: str) -> tuple[str | None, str]:
    if not sci:
        return None, ""
    d = fetch("gbif", "https://api.gbif.org/v1/species/match?" + urllib.parse.urlencode({"name": sci, "verbose": "false"}))
    if not d or d.get("matchType") in (None, "NONE") or d.get("confidence", 0) < 80:
        return None, ""
    # 只對到屬以上時，界門綱仍可用，但記下比到的名稱
    return gbif_group(d), f'{d.get("canonicalName", "")}（{d.get("class") or d.get("phylum") or d.get("kingdom")}）'


def tbn(name: str) -> tuple[str | None, str]:
    d = fetch("tbn", "https://www.tbn.org.tw/api/v26/taxon?" + urllib.parse.urlencode({"name": name, "limit": 50}))
    rows = (d or {}).get("data") or []
    exact = [r for r in rows if name in ((r.get("vernacularName") or ""), (r.get("simplifiedScientificName") or ""))]
    pick = exact or rows
    groups = {taxa.taicol_group(r.get("kingdom") or "", r.get("phylum") or "", r.get("class") or "") for r in pick}
    groups.discard(None)
    if not groups:
        return None, ""
    label = "、".join(sorted({f'{r.get("vernacularName") or r.get("simplifiedScientificName")}（{r.get("taxonGroup") or r.get("class")}）' for r in pick[:3]}))
    if len(groups) > 1:
        return "|".join(sorted(groups)), label
    return groups.pop(), label


def used_names() -> list[dict]:
    """taxa.py 在所有發表中實際用到的名稱。"""
    table, rx = taxa._names()
    info = {r["name"]: r for r in taxa._tsv(DIR / "names.tsv")}
    recs = json.loads((REPO / "data" / "presentations.json").read_text(encoding="utf-8"))
    seen: dict[tuple[str, str], dict] = {}
    for r in recs:
        for text in (r.get("title") or "", " ".join(r.get("species") or []), " ".join(r.get("keywords") or [])):
            t = taxa._mask_places(text.replace("台", "臺"))
            for m in rx.finditer(t):
                n = m.group(0)
                if table.get(n) and ("dict", n) not in seen:
                    rep = (info.get(n, {}).get("taxa") or "").split(";")[0].split("|")
                    seen[("dict", n)] = {"kind": "dict", "name": n, "taicol_group": table[n],
                                         "taicol_sci": rep[1] if len(rep) > 1 else ""}
    tx = {r["taxon_id"]: r for r in taxa._tsv(REPO / "data" / "extra" / "species" / "taxa.tsv")}
    for r in taxa._tsv(REPO / "data" / "extra" / "species" / "paper_taxa.tsv"):
        t = tx.get(r["taxon_id"])
        if r["status"] != "matched" or r["source"] not in ("species", "title_sci") or not t:
            continue
        key = ("match", r["name_in_source"])
        if key not in seen:
            seen[key] = {"kind": "match", "name": r["name_in_source"],
                         "taicol_group": taxa.taicol_group(t["kingdom"], t["phylum"], t["class"]) or "",
                         "taicol_sci": t["accepted_name"]}
    return list(seen.values())


def main():
    items = used_names()
    print(f"要驗證的名稱：{len(items)}（中文名對照 {sum(i['kind'] == 'dict' for i in items)}、TaiCOL 比對 {sum(i['kind'] == 'match' for i in items)}）")
    # 先以兩條執行緒分別向 TBN、GBIF 查詢（各自維持請求間隔），結果都進快取
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as ex:
        a = ex.submit(lambda: [tbn(it["name"]) for it in items])
        b = ex.submit(lambda: [gbif(it["name"] if it["name"][:1].isascii() else it["taicol_sci"]) for it in items])
        a.result(), b.result()
    out = []
    for i, it in enumerate(items, 1):
        is_sci = it["name"][:1].isascii()
        tg, tn = tbn(it["name"])
        gg, gn = gbif(it["name"] if is_sci else it["taicol_sci"])
        votes = [g for g in (tg, gg) if g]
        tc = it["taicol_group"]
        if not votes:
            verdict = "unverified"
        elif all(tc in v.split("|") for v in votes):
            verdict = "agree"
        elif not any(tc in v.split("|") for v in votes):
            verdict = "conflict"
        else:
            verdict = "mixed"
        out.append({**it, "tbn_group": tg or "", "tbn_name": tn, "gbif_group": gg or "", "gbif_name": gn, "verdict": verdict})
        if i % 200 == 0:
            print(f"  {i}/{len(items)}")
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(Counter(o["verdict"] for o in out), "→", OUT)


if __name__ == "__main__":
    main()
