"""補齊早年摘要：把掃描的摘要集做 OCR，依題目對應到既有的篇，輸出 data/extra/abstracts/<年>.tsv。

這幾屆（1993、1994、1996、1997、2000、2001）的題目與作者已在主總表中，只缺摘要，
所以不另寫 sources 模組，而是由 build.py 讀 abstracts/<年>.tsv 把摘要補進對應的篇（abstract_level=ocr）。

步驟：
  python3 tools/ocr_abstracts.py ocr <年>       轉圖（必要時轉正）並以 macOS Vision OCR，快取在 data/extra/ocr<年>/
  python3 tools/ocr_abstracts.py match <年>     依題目把每篇的摘要切出來 → data/extra/abstracts/<年>.tsv
                                                並輸出 data/review/abstracts_<年>.md 供人工核對

OCR：macOS Vision（zh-Hant + en-US，不做語言校正），與 sources/y2008.py 相同。
來源檔與頁面範圍見 SOURCES。
"""

from __future__ import annotations

import csv
import difflib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # abec/
DATA = ROOT / "data"
RAW = ROOT.parent / "各屆動物行為研討會資料-2"
OLD = ROOT.parent / "舊筆電資料"

# 年 → (來源種類, 路徑, 說明)
SOURCES = {
    2000: ("pdf", RAW / "2000" / "2000年動行摘要（2021手機掃描）.pdf"),
    2001: ("pdf", RAW / "2001" / "2001動行摘要集.pdf"),
    1993: ("img", RAW / "1993" / "1993_image"),
    1994: ("img", RAW / "1994" / "1994圖檔_20170225"),
    1996: ("img", RAW / "1996" / "1996圖檔"),
    1997: ("img", RAW / "1997" / "1997圖檔"),
}

# 一頁（一張照片）一篇摘要的年份
ONE_PER_PAGE = {1996, 1997, 2000, 2001}
# 已人工轉正的年份（.src 檔記「人工轉正」）：不再自動判斷方向
UPRIGHT = {1993}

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
      var o = res.objectAtIndex(i), b = o.boundingBox, c = o.topCandidates(1).objectAtIndex(0);
      lines.push([b.origin.x.toFixed(4), (1 - b.origin.y - b.size.height).toFixed(4), b.size.width.toFixed(4),
                  b.size.height.toFixed(4), c.confidence.toFixed(2), c.string.js].join("\t"));
    }
    $(lines.join("\n")).writeToFileAtomicallyEncodingError(argv[k].replace(/\.png$/, ".vision.tsv"), true, 4, null);
  }
  return "ok";
}
"""


def cache(year: int) -> Path:
    return DATA / "extra" / f"ocr{year}"


def vision(pngs: list[Path]):
    js = pngs[0].parent / "_ocr.js"
    js.write_text(_JXA, encoding="utf-8")
    for i in range(0, len(pngs), 20):
        subprocess.run(["osascript", "-l", "JavaScript", str(js), *map(str, pngs[i:i + 20])], check=True,
                       stdout=subprocess.DEVNULL)
    js.unlink()


def read_tsv(p: Path) -> list[dict]:
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        x, y, w, h, conf, t = ln.split("\t", 5)
        out.append({"x": float(x), "y": float(y), "w": float(w), "h": float(h), "c": float(conf), "t": t})
    return out


def score(lines: list[dict]) -> float:
    return sum(len(l["t"]) * l["c"] for l in lines)


def ocr(year: int):
    kind, src = SOURCES[year]
    d = cache(year)
    d.mkdir(parents=True, exist_ok=True)
    if kind == "pdf":
        if not list(d.glob("p-*.png")):
            subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", str(src), str(d / "p")], check=True)
        todo = [p for p in sorted(d.glob("p-*.png")) if not p.with_suffix(".vision.tsv").exists()]
        if todo:
            vision(todo)
        return
    # 照片：轉成灰階 PNG；方向不明時四個方向都試，取辨識字數×信心最高的方向
    files = sorted(f for f in src.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".tif"))
    for i, f in enumerate(files, 1):
        out = d / f"p-{i:03d}.png"
        if out.with_suffix(".vision.tsv").exists():
            continue
        best = None
        for rot in (0, 180, 90, 270):
            tmp = d / f"_r{rot}.png"
            subprocess.run(["sips", "-s", "format", "png", "-r", str(rot), "-Z", "3000", str(f), "--out", str(tmp)],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            vision([tmp])
            s = score(read_tsv(tmp.with_suffix(".vision.tsv")))
            if best is None or s > best[0]:
                best = (s, rot)
            if rot == 0 and s > 400:   # 正向就辨識得很好，不必再試
                break
        rot = best[1]
        shutil.move(d / f"_r{rot}.png", out)
        shutil.move(d / f"_r{rot}.vision.tsv", out.with_suffix(".vision.tsv"))
        (d / f"p-{i:03d}.src").write_text(f"{f.name}\t{rot}\n", encoding="utf-8")
        for t in d.glob("_r*"):
            t.unlink()
        print(f"{year} {f.name} → p-{i:03d}（轉 {rot}°）", flush=True)


# ---------- 對應題目、切出摘要 ----------

VARIANT = str.maketrans("台裏羣峯綫啓爲衆溼踪栖污烟麽牀鷄", "臺裡群峰線啟為眾濕蹤棲汙煙麼床雞")


def norm(s: str) -> str:
    """比對用：去掉空白與標點、異體字統一、英文小寫"""
    s = s.translate(VARIANT).lower()
    return re.sub(r"[^0-9a-z\u3400-\u9fff]", "", s)


RUNNING = re.compile(r"^(\d{4}\s*年?\s*)?動物行[為爲].{0,6}研討會(\s*\d{4})?$")  # 頁首、頁尾的書眉
PAGE_NO = re.compile(r"^[\s\-—–－~·.()（）0-9IVXivx]*$")


# 頁面方向：翻拍照片可能轉了 90°、180°、270°。Vision 不管方向都讀得出每一行，但座標是照片的座標，
# 行序會亂。依框的長寬判斷是否轉了 90°，再依「題目在上、內文在下」決定方向。
ROTATION: dict[tuple[int, int], int] = {}   # (年, 頁) → 採用的方向（校對時把原稿圖轉正用）
LAST_ROT = [0]
TRANSFORMS = {
    0: lambda l: l,
    180: lambda l: {**l, "x": 1 - l["x"] - l["w"], "y": 1 - l["y"] - l["h"]},
    90: lambda l: {**l, "x": l["y"], "y": 1 - l["x"] - l["w"], "w": l["h"], "h": l["w"]},
    270: lambda l: {**l, "x": 1 - l["y"] - l["h"], "y": l["x"], "w": l["h"], "h": l["w"]},
}


def _title_line(ls: list[dict], titles: list[str]):
    best = None
    for l in ls:
        k = norm(l["t"])
        if len(k) < 6:
            continue
        for t in titles:
            if not 0.5 * len(t) <= len(k) <= 1.8 * len(t) + 6:
                continue
            sm = difflib.SequenceMatcher(None, t, k, autojunk=False)
            if sm.quick_ratio() > 0.55:
                c = sum(b.size for b in sm.get_matching_blocks()) / len(t)
                if c > 0.7 and (best is None or c > best[0]):
                    best = (c, l)
    return best[1] if best else None


def orient(ls: list[dict], titles: list[str]) -> list[dict]:
    hs = sorted(l["h"] for l in ls); ws = sorted(l["w"] for l in ls)
    rotated = hs[len(hs) // 2] > ws[len(ws) // 2]
    cands = (90, 270) if rotated else (0, 180)
    tl = _title_line(ls, titles) if titles else None
    if tl is None:
        rot = max(cands, key=lambda r: (endings(ls, r), header_top(ls, r)))
        LAST_ROT[0] = rot
        return [TRANSFORMS[rot](l) for l in ls]
    def goodness(rot):
        f = TRANSFORMS[rot]
        t = f(tl)
        conv = [f(l) for l in ls if len(l["t"]) > 15]
        return sum(1 for o in conv if o["y"] > t["y"]) - sum(1 for o in conv if o["y"] < t["y"])
    rot = max(cands, key=lambda r: (endings(ls, r), goodness(r), header_top(ls, r)))
    LAST_ROT[0] = rot
    return [TRANSFORMS[rot](l) for l in ls]


def header_top(ls: list[dict], rot: int) -> float:
    """題目、作者等短行在上、內文長行在下：長行的平均高度位置減去短行的"""
    conv = [TRANSFORMS[rot](l) for l in ls]
    full = sorted(l["w"] for l in conv)[int(len(conv) * 0.85)]
    lo = [l["y"] for l in conv if l["w"] >= 0.7 * full]
    sh = [l["y"] for l in conv if l["w"] < 0.5 * full and re.search(r"[\u3400-\u9fff]", l["t"])]
    return (sum(lo) / len(lo) - sum(sh) / len(sh)) if lo and sh else 0.0


def endings(ls: list[dict], rot: int) -> int:
    """段落最後一行（短、以句號結尾）在正確方向下靠左對齊：比較它離左右兩側長行邊界的距離"""
    f = TRANSFORMS[rot]
    conv = [f(l) for l in ls]
    full = sorted(l["w"] for l in conv)[int(len(conv) * 0.85)]
    longs = [l for l in conv if l["w"] >= 0.8 * full]
    sc = 0
    for l in conv:
        if l["w"] < 0.6 * full and re.search(r"[。.]$", l["t"].strip()):
            near = [o for o in longs if o["x"] < l["x"] + l["w"] and o["x"] + o["w"] > l["x"] and abs(o["y"] - l["y"]) < 0.08]
            if not near:
                continue
            lg = l["x"] - min(o["x"] for o in near)
            rg = max(o["x"] + o["w"] for o in near) - (l["x"] + l["w"])
            sc += 1 if lg < rg else -1
    return sc


def page_lines(year: int, titles: list[str] | None = None) -> list[dict]:
    """依閱讀順序排好的全部 OCR 行（兩欄版面先左欄再右欄），每行記頁碼與所在欄的左右界"""
    out = []
    tnorm = [norm(t) for t in titles or []]
    for p in sorted(cache(year).glob("p-*.vision.tsv")):
        page = int(p.stem.split("-")[1].split(".")[0])
        ls = [l for l in read_tsv(p) if l["t"].strip() and not PAGE_NO.match(l["t"]) and l["c"] >= 0.2
              and not RUNNING.match(l["t"].strip())]
        if ls and year not in UPRIGHT:
            ls = orient(ls, tnorm)
            ROTATION[(year, page)] = LAST_ROT[0]
        # 議程表、目次、名單等表格頁不是摘要：行數很多，或開頭寫著目次／目錄／議程
        # 議程表（很多「8:30-8:45」這類時間）、目次、名單不是摘要頁
        times = sum(1 for l in ls if re.search(r"\d{1,2}\s*[:：;]\s*\d{2}", l["t"]))
        if not ls or times >= 4 or any(re.search(r"目次|目錄|議程|通訊錄|名單|順序表", l["t"]) for l in ls[:4]):
            continue
        # 通訊錄、報名名單（email、電話、地址）：整頁排除，不能混進摘要
        pii = sum(1 for l in ls if re.search(r"@|\b0\d{1,2}[-－)）]\s*\d{6,8}|\d+\s*號|[路街]\S{0,6}\d+", l["t"]))
        if pii >= 3:
            continue
        lens = sorted(len(l["t"]) for l in ls)
        if len(ls) > 110 or lens[len(lens) // 2] < 6:   # 行很多又很短：名單或通訊錄
            continue
        # 兩欄版面：以版心的中線分欄（翻拍照片的版心不一定在照片正中央）
        x0 = sorted(l["x"] for l in ls)[len(ls) // 20]
        x1 = sorted(l["x"] + l["w"] for l in ls)[-(len(ls) // 20) - 1]
        mid = (x0 + x1) / 2
        narrow = [l for l in ls if l["w"] < 0.55 * (x1 - x0)]
        two = len(narrow) > 0.7 * len(ls) and sum(l["x"] > mid - 0.02 for l in narrow) > 5 and sum(l["x"] + l["w"] < mid + 0.02 for l in narrow) > 5
        cols = [[l for l in ls if l["x"] + l["w"] / 2 < mid], [l for l in ls if l["x"] + l["w"] / 2 >= mid]] if two else [ls]
        for ci, col in enumerate(cols):
            if not col:
                continue
            col.sort(key=lambda l: (round(l["y"] / 0.006), l["x"]))
            # 同一列被拆成兩個框（常見於中文接英文學名）：接回一行
            merged: list[dict] = []
            for l in sorted(col, key=lambda l: (l["y"], l["x"])):
                m = next((o for o in reversed(merged[-3:]) if abs((o["y"] + o["h"] / 2) - (l["y"] + l["h"] / 2)) < 0.5 * min(o["h"], l["h"])
                          and 0 <= l["x"] - (o["x"] + o["w"]) < 0.06), None)
                if m:
                    sep = " " if re.search(r"[A-Za-z0-9,.)]$", m["t"]) and re.match(r"[A-Za-z(0-9]", l["t"]) else ""
                    m.update(t=m["t"] + sep + l["t"], w=l["x"] + l["w"] - m["x"], c=min(m["c"], l["c"]))
                else:
                    merged.append(dict(l))
            col = sorted(merged, key=lambda l: (round(l["y"] / 0.006), l["x"]))
            ws = sorted(l["w"] for l in col)
            full = ws[int(len(ws) * 0.85)]
            # 欄的左界：取內文長行的最小 x（排除掃描邊緣的雜點）
            longs = sorted(l["x"] for l in col if l["w"] >= 0.6 * full)
            left = longs[len(longs) // 10] if longs else min(l["x"] for l in col)
            # 翻拍照片常拍到隔壁頁的邊緣：明顯在本欄左界之外的行不要
            col = [l for l in col if l["x"] >= left - 0.06]
            for l in col:
                out.append({**l, "page": page, "col": ci, "left": left, "full": full})
    return out


def is_body(l: dict) -> bool:
    return l["w"] >= 0.7 * l["full"]


def is_indented(l: dict) -> bool:
    off = l["x"] - l["left"]
    return 0.012 <= off <= 0.09 and l["w"] >= 0.55 * l["full"]


AFFIL = re.compile(r"大學|研究所|學系|學院|研究院|博物館|試驗所|中心|管理處|保護區|Institute|University|Department|Museum|College|Academia")


def header_like(t: str) -> bool:
    """作者行或單位行：短、含單位名稱，或多個「、」而沒有句讀"""
    t = t.strip()
    if len(t) < 40 and re.search(r"（[^）]*(所|系|院|中心|處|館|園)）$", t):
        return True
    if len(t) < 30 and AFFIL.search(t) and not re.search(r"[。，；]|\d{3,}", t):
        return True
    if len(t) < 60 and (t.count("、") >= 2 or t.count(",") >= 2 or "*" in t) and not re.search(r"[。；，]", t) and not re.search(r"\b(the|of|and|in)\b.*\b(the|of|and|in)\b", t):
        return True
    return False


def join(lines: list[dict]) -> str:
    """把行接成段落：縮排的行另起一段；英文行之間補空格、行尾連字號接回"""
    paras: list[str] = []
    for l in lines:
        t = l["t"].strip()
        prev = paras[-1] if paras else ""
        # 縮排而且上一行是句子的結尾，才另起一段（翻拍歪斜時，一般行也可能被誤判為縮排）
        if not paras or (is_indented(l) and re.search(r"[。.！？!?」）)]$", prev)):
            paras.append(t)
            continue
        if re.search(r"[A-Za-z,.;:)]$", prev) and re.match(r"[A-Za-z(0-9]", t):
            paras[-1] = prev[:-1] + t if prev.endswith("-") and re.match(r"[a-z]", t) else prev + " " + t
        else:
            paras[-1] = prev + t
    return "\n".join(p for p in paras if p)


def match(year: int):
    recs = [p for p in json.loads((DATA / "presentations.json").read_text(encoding="utf-8")) if p["year"] == year]
    lines = page_lines(year, [r["title"] for r in recs])
    keys = [norm(l["t"]) for l in lines]
    # 每篇：在 1–3 行的視窗裡找和題目最像的位置
    found = []
    strong: set[int] = set()   # 任何一篇題目的高分位置（包括重複翻拍的同一頁），摘要切到這裡為止
    for r in recs:
        tn = norm(r["title"])
        if not tn:
            continue
        cands = []  # (分數, 起始行, 行數)
        for i in range(len(lines)):
            acc = ""
            for k in range(3):
                if i + k >= len(lines):
                    break
                acc += keys[i + k]
                # 題目行可能接著作者、編號（1994：「（1）題目—作者（單位）」），所以比的是「題目被涵蓋的比例」
                if not acc or len(acc) < 0.7 * len(tn) or len(acc) > 1.6 * len(tn) + 24:
                    continue
                sm = difflib.SequenceMatcher(None, tn, acc, autojunk=False)
                if sm.real_quick_ratio() < 0.5 or sm.quick_ratio() < 0.5:
                    continue
                m = sum(bl.size for bl in sm.get_matching_blocks())
                q = m / len(tn) - 0.002 * max(0, len(acc) - len(tn))
                if q >= 0.6:
                    cands.append((q, i, k + 1))
        strong.update(i for q, i, k in cands if q >= 0.85)
        if not cands:
            found.append((r, 0.0, -1, 0))
            continue
        # 題目常先出現在前面的議程表：在分數接近最高的位置中，選後面接著摘要內文（長行）的那一個
        top = max(c[0] for c in cands)
        def body_after(c):
            q, i, k = c
            pg = lines[i]["page"]
            nxt = [l for l in lines[i + k:i + k + 30] if l["page"] == pg]
            return sum(len(l["t"]) for l in nxt if is_body(l) and len(l["t"]) > 15)
        best = max((c for c in cands if c[0] >= top - 0.08), key=lambda c: (body_after(c) > 80, c[0], body_after(c)))
        found.append((r, *best))
    ok = sorted([f for f in found if f[1] >= 0.6], key=lambda f: f[2])
    starts = [f[2] for f in ok]
    rows, review = [], [f"# {year} 摘要 OCR 對應結果（請抽查）\n"]
    for n, (r, q, i, k) in enumerate(ok):
        later = sorted({st for st in starts[n + 1:] if st > i} |
                       {st for st in strong if st >= i + k and lines[st]["page"] != lines[i]["page"]})
        end = later[0] if later else len(lines)
        seg = lines[i + k:end]
        # 跳過作者、單位、英文題目等表頭：摘要從第一行「縮排的長行」開始；找不到時從第一行長行開始
        b = next((j for j, l in enumerate(seg) if (is_indented(l) or is_body(l)) and
                  not (header_like(l["t"]) and l["w"] < 0.75 * l["full"])), len(seg))
        # 中文摘要前的英文題目與作者（1994）：題目是中文、後面還有中文內文時，開頭的純英文行和作者行都算表頭
        cjk = re.compile(r"[\u3400-\u9fff]")
        if cjk.search(r["title"]):
            while b < len(seg) and (header_like(seg[b]["t"]) or not cjk.search(seg[b]["t"]) or
                                    re.match(r"^[一—\-]?\s*[\u4e00-\u9fff]{2,4}[（(][^）)]*[）)]", seg[b]["t"])) and \
                    any(cjk.search(l["t"]) and len(l["t"]) > 15 for l in seg[b + 1:b + 14]):
                b += 1
        en_header = " ".join(l["t"].strip() for l in seg[:b] if not cjk.search(l["t"]))
        body = seg[b:]
        # 一頁（一張照片）只有一篇的年份：下一篇題目所在的頁，題目之前的行是翻拍雜訊，不算本篇
        if year in ONE_PER_PAGE and later:
            nxt_page = lines[later[0]]["page"]
            body = [l for l in body if l["page"] != nxt_page or l["page"] == lines[i]["page"]]
        # 一篇摘要最多延續到下一頁（翻拍照片的年份最多再下一頁）：避免最後一篇一路吃到封底
        span = 1 if year in ONE_PER_PAGE else 2
        body = [l for l in body if l["page"] <= lines[i]["page"] + span]
        # 手寫的評審註記：Vision 信心低（0.3）又短的行不要；結尾沒有句讀的零碎短行也去掉
        body = [l for l in body if not (l["c"] <= 0.3 and l["w"] < 0.5 * l["full"])]
        while body and body[-1]["w"] < 0.5 * body[-1]["full"] and not re.search(r"[。.．）)」]$", body[-1]["t"].strip()):
            body.pop()
        text = join(body)
        pages = sorted({l["page"] for l in [lines[i], *body]})
        rows.append({"id": r["id"], "pages": ",".join(map(str, pages)), "score": f"{q:.2f}", "header": " / ".join(l["t"] for l in seg[:b]), "en_header": en_header,
                     "abstract": text})
        review.append(f"## {r['id']}　{r['title']}\n\n- 對應分數 {q:.2f}，頁 {pages}\n- 表頭：{' / '.join(l['t'] for l in seg[:b])}\n\n{text[:400]}{'⋯' if len(text) > 400 else ''}\n")
    miss = [f[0] for f in found if f[1] < 0.6]
    review.append("## 沒有對應到的篇\n\n" + "\n".join(f"- {r['id']} {r['title']}（最高 {f:.2f}）" for r, f, *_ in
                                                     [(f[0], f[1]) for f in found if f[1] < 0.6]) + "\n")
    out = DATA / "extra" / "abstracts"
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"{year}.tsv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, ["id", "pages", "score", "header", "en_header", "abstract"], delimiter="\t")
        w.writeheader()
        for row in rows:
            w.writerow({**row, "abstract": row["abstract"].replace("\n", "\\n")})
    (DATA / "review").mkdir(exist_ok=True)
    (DATA / "review" / f"abstracts_{year}.md").write_text("\n".join(review), encoding="utf-8")
    print(f"{year}：{len(recs)} 篇，對應到 {len(rows)} 篇，未對應 {len(miss)} 篇 → data/extra/abstracts/{year}.tsv")


# ---------- 原稿頁面圖 ----------

def pages(year: int):
    """把對應到摘要的頁轉成 data/pages/<年>/ocr-p<頁>.avif（寬 1240），含 email、電話、地址的行先塗白。
    翻拍照片（1993–1997）有評審的手寫註記，不輸出頁面圖。"""
    sys.path.insert(0, str(ROOT / "pipeline"))
    from PIL import Image, ImageDraw
    from abec.sources import common as C
    from abec.pages import _ADDR, _PLACE, make_thumb
    rows = list(csv.DictReader((DATA / "extra" / "abstracts" / f"{year}.tsv").open(encoding="utf-8"), delimiter="\t"))
    pf = DATA / "extra" / "abstracts" / f"{year}.proof.tsv"   # 校對時更正的頁碼優先
    fix = {r["id"]: r["pages"] for r in csv.DictReader(pf.open(encoding="utf-8"), delimiter="\t") if r.get("pages")} if pf.exists() else {}
    want = sorted({int(p) for r in rows if r["abstract"] for p in fix.get(r["id"], r["pages"]).split(",") if p})
    out = DATA / "pages" / str(year)
    out.mkdir(parents=True, exist_ok=True)
    log = []
    for pg in want:
        dest = out / f"ocr-p{pg:03d}.avif"
        im = Image.open(cache(year) / f"p-{pg:03d}.png").convert("L")
        W, H = im.size
        dr = ImageDraw.Draw(im)
        n = 0
        for l in read_tsv(cache(year) / f"p-{pg:03d}.vision.tsv"):
            t = l["t"]
            # 內文長行裡偶爾有「1號」「@」之類的誤判：地址只認短行，「@」要構成 email
            if C.EMAIL.search(t) or C.PHONE.search(t) or C.is_pii_line(t) or (_ADDR.search(t) and _PLACE.search(t) and len(t) < 40 and l["w"] < 0.5):
                dr.rectangle(((l["x"] - 0.01) * W, (l["y"] - 0.004) * H, (l["x"] + l["w"] + 0.01) * W, (l["y"] + l["h"] + 0.004) * H), fill=255)
                n += 1
        im.thumbnail((1240, 1240 * H // W))
        im.save(dest, "AVIF", quality=60)
        make_thumb(dest, im)
        log.append(f"{dest.name}\t{n}")
    (out / "ocr-redactions.tsv").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"{year}：{len(want)} 頁 → data/pages/{year}/（塗白 {sum(int(x.split(chr(9))[1]) for x in log)} 處）")


if __name__ == "__main__":
    cmd, year = sys.argv[1], int(sys.argv[2])
    {"ocr": ocr, "match": match, "pages": pages}[cmd](year)
