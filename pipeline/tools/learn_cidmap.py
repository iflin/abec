"""學出字型對照表壞掉的 PDF 的「字形編號 → 字」對照：python3 pipeline/tools/learn_cidmap.py 2011

輸出 pipeline/abec/sources/cidmaps/<年>.json。兩年互相參考，先跑 2011 再跑 2012，再跑一次 2011。
作者索引頁的字形編號另成一套，不納入學習。作法：
  1. 偏移量先驗：字形依編號分段，每段找讓解碼結果最像中文（以 OCR 文字字頻計分）的
     Big5 偏移量；分數夠高的段落採用（常用字區段大多照 Big5 順序）。
  2. 對齊投票：每頁 PDF 文字（未知字形用佔位字元）與同一段 OCR 文字逐字對齊，
     對齊到的 OCR 字就是一票。
  3. 順序推斷：前後最近的錨點（有 OCR 佐證的字形，去掉孤立值）差值相同時，中間的字形照同一
     差值解碼。這比 OCR 投票可靠（OCR 會一貫把「鷴」認成「鹇」、「蠵」認成「纗」）。
     但投票字的差值若屬於常見差值族（≥3 個錨點，代表另一組交錯排列的字形），以投票為準。
  4. 決定：順序推斷 ＞ 偏移量先驗（OCR 沒有反對時）＞ 投票（≥ 2 票且過半數）＞ 單票 ＞ 無法解碼。
  5. 上下文：證據薄弱的字形（無法解碼、單票、≤2 票、順序與單票不一致）另以各差值族的候選字、
     投票字、另一年同名字型的同一字形、另一年已更正的 OCR 一貫錯字（鶬→鷦），比對雙字頻率（語料為數位原生年份的摘要與
     主總表題目），證據明顯較強時改用（例如 2012 的「綠◆龜」→「蠵」）。
     先驗與多數票衝突時以票數為準（票 ≥ 3 且 ≥ 75% 一致）。先驗字與同字型中使用次數
     更多的字形重複時，視為偏移量判錯，不採用。
每個字形都記下來源（offset／vote）、票數與一致率，供人工審查。
"""

from __future__ import annotations

import bisect
import collections
import difflib
import json
import math
import os
import re
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import pdfplumber  # noqa: E402

from abec import config  # noqa: E402
from abec import normalize as N  # noqa: E402
from abec.sources import common as C  # noqa: E402
from abec.sources import pdfglyph as G  # noqa: E402

SOURCES = {
    2011: ("raw_main", "2011/2011-論文集.pdf", "2011/2011-論文集_OCR.docx"),
    2012: ("raw_extra", "2012/2012摘要集.pdf", "2012/2012摘要集_OCR.docx"),
}
PUA = 0xF0000
_CID = re.compile(r"\(cid:(\d+)\)")


def _clean(s: str) -> str:
    s = N.fold_compat(s).translate(N.VARIANTS)
    return re.sub(r"\s+", "", s)


_VARIANT = str.maketrans({"〜": "～", "鈎": "鉤", "濶": "闊", "鲴": "鯝", "鳙": "鱅", "様": "樣", "内": "內", "键": "鍵", "曱": "甲", "呑": "吞", "屛": "屏",
                          "録": "錄", "産": "產", "敍": "敘", "鶫": "鶇", "舆": "與"})


def _to_big5(ch: str) -> str | None:
    t = ch.translate(_VARIANT)
    if G.char_index(t) is None:
        import opencc
        t = opencc.OpenCC("s2t").convert(t)
    return t if G.char_index(t) is not None else None


# Adobe Symbol 編碼（SymbolMT 的字形編號 ＝ 編碼 − 29）
_SYMBOL = dict(zip(range(0x41, 0x5B), "ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ"))
_SYMBOL.update(zip(range(0x61, 0x7B), "αβχδεφγηιϕκλμνοπθρστυϖωξψζ"))
_SYMBOL.update({0xA3: "≤", 0xB0: "°", 0xB1: "±", 0xB3: "≥", 0xB4: "×", 0xB5: "∝", 0xB8: "÷", 0xB9: "≠",
                0xBB: "≈", 0xAE: "→", 0xAC: "←", 0xD7: "·", 0x2D: "−", 0x2B: "+", 0x3D: "="})


def symbol_char(gid: int) -> str | None:
    return _SYMBOL.get(gid + 29)


def collect_pages(pdf):
    """每頁轉成字串：CID 字形換成佔位字元（每個 (字型, 字形) 一個）。"""
    reg: dict[tuple, int] = {}
    pages = []
    counts = collections.Counter()

    def dec(c):
        t = c["text"]
        if "(cid:" not in t:
            return t
        f = G.font_key(c["fontname"])
        out = ""
        for m in _CID.finditer(t):
            k = (f, int(m.group(1)))
            if k not in reg:
                reg[k] = len(reg)
            counts[k] += 1
            out += chr(PUA + reg[k])
        return out

    for page in pdf.pages:
        text = page.extract_text() or ""
        if len(re.findall(r"\b[OP][A-Z0-9]-\d{2}\b", text)) >= 10:
            break  # 作者索引頁（一頁有大量議程編號）：字形編號另成一套，不納入
        pages.append("".join(ln["text"] for ln in G.lines(page, dec)))
    return pages, reg, counts


def offset_prior(counts, logf, chars):
    """每個字型、每 40 個字形一段，找最佳偏移量；分數 ≥ 4.5 的段落採用。"""
    M = len(chars)
    lf = np.concatenate([logf, [-5.0]])
    prior = {}
    by_font = collections.defaultdict(dict)
    for (f, g), n in counts.items():
        by_font[f][g] = n
    offs = np.arange(-500, 22000)
    for f, cnt in by_font.items():
        gs = np.array(sorted(cnt))
        for s in range(0, len(gs), 40):
            g = gs[s:s + 40]
            c = np.array([cnt[x] for x in g])
            idx = g[:, None] - offs[None, :]
            idx = np.where((idx >= 0) & (idx < M), idx, M)
            sc = (lf[idx] * c[:, None]).sum(0)
            best = int(sc.argmax())
            if sc[best] / c.sum() >= 4.5 and len(g) >= 8:
                o = int(offs[best])
                for x in g:
                    ch = chars[x - o] if 0 <= x - o < M else None
                    if ch:
                        prior[(f, int(x))] = ch
    return prior


def clean_corpus() -> collections.Counter:
    """雙字頻率語料：數位原生年份的摘要與關鍵字、所有年份主總表的題目（不含 OCR 年份的摘要）。"""
    recs = json.loads((config.REPO / "data" / "presentations.json").read_text(encoding="utf-8"))
    bi = collections.Counter()
    for r in recs:
        texts = [(r.get("raw") or {}).get("master", {}).get("title") or r.get("title")]
        if r.get("abstract_level") == "digital" and r["year"] not in SOURCES:
            texts += [r.get("abstract"), " ".join(r.get("keywords") or [])]
        for t in texts:
            t = _clean(t or "")
            for i in range(len(t) - 1):
                bi[t[i:i + 2]] += 1
    return bi


def context_pass(year, out, pages, inv, families, anchor_set, stats):
    """上下文判斷：非錨點字形，在各差值族的候選字中，挑雙字頻率最高者。

    證據 = 該字形所有出現位置的「左字＋候選」「候選＋右字」在乾淨語料中的次數總和。
    最佳候選的證據 ≥ 3 且至少是目前選擇的 3 倍時才改。"""
    bi = clean_corpus()
    other = {}
    for y in SOURCES:
        q = G.CIDMAPS / f"{y}.json"
        if y != year and q.exists():
            other = json.loads(q.read_text(encoding="utf-8"))["fonts"]
    # 另一年以順序推斷更正過的 OCR 一貫錯字（「鶬→鷦」「纗→蠵」），在這一年也列為候選
    confusions = {v["vote_top"]: v["char"] for gs in other.values() for v in gs.values()
                  if v["how"] == "order>vote" and v.get("vote_top") and N.has_cjk(v["vote_top"])}
    ctx = collections.defaultdict(list)
    for p in pages:
        s = _clean(p)
        for i, ch in enumerate(s):
            if ord(ch) >= PUA:
                ctx[inv[ord(ch) - PUA]].append((s[i - 1] if i else "", s[i + 1] if i + 1 < len(s) else ""))

    def char_of(c):
        if ord(c) >= PUA:
            f, g = inv[ord(c) - PUA]
            return out[f][str(g)]["char"]
        return c

    for (f, g), occ in ctx.items():
        if g in anchor_set.get(f, ()):
            continue
        cur = out[f][str(g)]
        # 只用在證據薄弱的字形：無法解碼、單票、≤2 票、投票字是由簡體／日文字形換來的
        weak = cur["how"] in ("unknown", "vote1") or cur["char"] in confusions or \
            (cur["how"] == "vote" and (cur["votes"] <= 2 or cur.get("vote_top"))) or \
            (cur["how"] == "order" and cur.get("vote_top") and cur["votes"] <= 2)
        if not weak:
            continue
        # 順序推斷與單票不一致時，只在這兩者（與另一年的同字形）之間選，不另找候選
        cands = {cur["char"]} if cur["how"] == "order" else \
            {G.big5_index_char(g - d) for d in families.get(f, ())} | {cur["char"]}
        if cur.get("vote_top") and G.char_index(cur["vote_top"]) is not None:
            cands.add(cur["vote_top"])
        # 另一年同名字型的同一字形：兩年的一級字區偏移量不同（436／450），只在二級字區參考
        if cur["char"] in confusions:
            cands.add(confusions[cur["char"]])
        o = other.get(f, {}).get(str(g)) if g > 6300 else None
        if o and o["how"] in ("order", "order>vote", "offset"):
            cands.add(o["char"])
        cands = {c for c in cands if c and c != G.UNKNOWN}
        if len(cands) < 2 and cur["char"] != G.UNKNOWN:
            continue
        occ = [(char_of(l) if l else "", char_of(r) if r else "") for l, r in occ]

        def ev(c):
            return sum(bi[l + c] + bi[c + r] for l, r in occ)
        best = max(cands, key=ev, default=None)
        if best is None:
            continue
        e_best, e_cur = ev(best), (ev(cur["char"]) if cur["char"] != G.UNKNOWN else 0)
        if best != cur["char"] and e_best >= 3 and e_best >= 3 * max(e_cur, 1):
            stats[cur["how"]] -= 1
            stats["context"] += 1
            cur.update({"char": best, "how": "context", "context_from": cur["char"],
                        "context_was": cur["how"], "evidence": e_best})


def main():
    year = int(sys.argv[1])
    cfg = config.load()
    root_key, pdf_rel, ocr_rel = SOURCES[year]
    root = config.path(cfg["sources"][root_key])
    ocr = _clean("".join(C.docx_paragraphs(root / ocr_rel)))
    freq = collections.Counter(ocr)
    chars = [G.big5_index_char(i) for i in range((0xF9 - 0xA1 + 1) * 157)]
    logf = np.array([math.log(freq.get(ch, 0) + 0.1) if ch else -5.0 for ch in chars])

    with pdfplumber.open(str(root / pdf_rel)) as pdf:
        pages, reg, counts = collect_pages(pdf)
    inv = {v: k for k, v in reg.items()}
    prior = offset_prior(counts, logf, chars)
    print(f"{year}: 字形 {len(reg)} 種、{sum(counts.values())} 次；偏移量先驗 {len(prior)} 種")

    # 對齊投票：以先驗解碼的頁面文字找出 OCR 中的位置，再逐字對齊
    grams = collections.defaultdict(list)
    for i in range(len(ocr) - 8):
        grams[ocr[i:i + 8]].append(i)
    votes = collections.defaultdict(collections.Counter)
    for pno, p in enumerate(pages, 1):
        s = _clean(p)
        if not s:
            continue
        prior_s = "".join(prior.get(inv[ord(ch) - PUA], "?") if ord(ch) >= PUA else ch for ch in s)
        hits = []
        for i in range(0, len(prior_s) - 8, 4):
            g = prior_s[i:i + 8]
            if "?" not in g and len(grams.get(g, [])) == 1:
                hits.append(grams[g][0] - i)
        if len(hits) < 3:
            continue
        start = int(np.median(hits))
        lo, hi = max(0, start - 300), min(len(ocr), start + len(s) + 300)
        win = ocr[lo:hi]
        sm = difflib.SequenceMatcher(None, prior_s, win, autojunk=False)
        for tag, a0, a1, b0, b1 in sm.get_opcodes():
            if tag == "equal" or (tag == "replace" and a1 - a0 == b1 - b0 and a1 - a0 <= 3):
                for k in range(a1 - a0):
                    ch = s[a0 + k]
                    if ord(ch) >= PUA:
                        oc = win[b0 + k]
                        if N.has_cjk(oc) or not oc.isascii():
                            votes[inv[ord(ch) - PUA]][oc] += 1

    # 同一字型中，先驗字和另一個使用次數更多的字形重複：這段偏移量多半判錯（例如另一套字形區段），不採用
    owner = {}
    for k, ch in prior.items():
        key = (k[0], ch)
        if key not in owner or counts[k] > counts[owner[key]]:
            owner[key] = k
    prior = {k: ch for k, ch in prior.items() if owner[(k[0], ch)] == k}

    out = collections.defaultdict(dict)
    stats = collections.Counter()
    families, anchor_set = {}, {}
    by_font = collections.defaultdict(list)
    for k in counts:
        by_font[k[0]].append(k[1])
    for f, gs in by_font.items():
        gs.sort()
        # 錨點：OCR 有佐證的字形——偏移量先驗與多數票一致，或強票（≥3 票、≥75% 一致、Big5 字）。
        # 記下各錨點的「字形 − Big5 序號」。沒有 OCR 佐證的先驗不當錨點（偏移量可能判錯）。
        anchors = {}
        for g in gs:
            k = (f, g)
            v = votes.get(k, collections.Counter())
            total = sum(v.values())
            top, topn = v.most_common(1)[0] if v else (None, 0)
            if k in prior and top == prior[k]:
                anchors[g] = g - G.char_index(prior[k])
            elif top and total >= 3 and topn / total >= 0.75 and G.char_index(top) is not None:
                anchors[g] = g - G.char_index(top)
        # 去掉孤立的錨點：差值只出現一次，或前後錨點差值相同、自己卻不同
        # （多半是 OCR 一貫的錯字，如「纗」「獮」「鶬」）
        once = {d for d, n in collections.Counter(anchors.values()).items() if n == 1}
        anchors = {g: d for g, d in anchors.items() if d not in once}
        ag = sorted(anchors)
        for i in range(1, len(ag) - 1):
            a, b, c = anchors[ag[i - 1]], anchors[ag[i]], anchors[ag[i + 1]]
            if a == c and b != a:
                anchors[ag[i]] = None
        anchors = {g: d for g, d in anchors.items() if d is not None}
        ag = sorted(anchors)
        family = {d for d, n in collections.Counter(anchors.values()).items() if n >= 3}
        families[f] = family
        anchor_set[f] = set(anchors)
        for g in gs:
            k = (f, g)
            n = counts[k]
            v = votes.get(k, collections.Counter())
            total = sum(v.values())
            top, topn = v.most_common(1)[0] if v else (None, 0)
            # 順序推斷：前後最近的錨點（排除自己）差值相同
            j = bisect.bisect_left(ag, g)
            lo = ag[j - 1] if j > 0 else None
            hi_j = j + 1 if j < len(ag) and ag[j] == g else j
            hi = ag[hi_j] if hi_j < len(ag) else None
            order = None
            if lo is not None and hi is not None and anchors[lo] == anchors[hi]:
                order = G.big5_index_char(g - anchors[lo])
            p = prior.get(k)
            if os.environ.get("DEBUG_GLYPH") == str(g):
                print("DEBUG", g, "lo", lo, lo and anchors[lo], "hi", hi, hi and anchors[hi], "order", order,
                      "top", top, total, "family?", sorted(family)[:20])
            strong = top and total >= 3 and topn / total >= 0.75
            # 投票字若屬於常見差值族（另一組交錯排列的字形），可信；否則是 OCR 錯字
            top_family = top is not None and G.char_index(top) is not None and g - G.char_index(top) in family
            if order and (top == order or p == order or not top or (not top_family and not strong)):
                ch, how = order, "order"
            elif order and not top_family:
                # 兩側鄰居都支持順序推斷，OCR 卻一致認成差值不合的字：多半是 OCR 一貫的錯誤
                ch, how = order, "order>vote"
            elif p and (not v or v.get(p, 0) >= topn):
                # 沒有順序佐證時，偏移量先驗只在 OCR 沒有反對時採用（人名罕用字常落在判錯的區段）
                ch, how = p, "offset"
            elif top and total >= 2 and topn / total > 0.5:
                ch, how = top, "vote"
            elif top and total == 1:
                ch, how = top, "vote1"
            else:
                ch, how = None, "unknown"
            if "Symbol" in f:  # 符號字型不會有漢字
                ch, how = (symbol_char(g), "symbol") if symbol_char(g) else \
                    ((ch, how) if ch and not N.has_cjk(ch) else (None, "unknown"))
            if ch is None and g < 40:
                ch, how = " ", "space"  # 字型最前面的字形：空白（索引中「姓名〓編號」的分隔）
            if ch and how.startswith("vote") and G.char_index(ch) is None:
                # OCR 的日文字形、簡體字：字型是 Big5，換成對應的 Big5 字；
                # 換不了的（蝽、酶、獴等 Big5 以外的學術用字，來自字型的擴充區）保留 OCR 字
                ch = _to_big5(ch) or ch.translate(_VARIANT)
            stats[how] += 1
            out[f][str(g)] = {"char": ch or G.UNKNOWN, "how": how, "uses": n, "votes": total,
                              "agree": round(topn / total, 2) if total else None,
                              **({"vote_top": top} if top and top != ch else {})}
    context_pass(year, out, pages, inv, families, anchor_set, stats)
    # 人工／看圖判讀的結果優先
    for f, gs in G.load_overrides(year).items():
        for g, v in gs.items():
            cur = out.get(f, {}).get(str(g))
            if cur:
                if cur["char"] != v["char"]:
                    cur["auto"] = cur["char"]
                cur.update({"char": v["char"], "how": v.get("by", "human")})
    # 破折號：OCR 常把「－」認成「一」。同字型中真正的「一」以順序／偏移量決定，其餘投票成「一」的字形是破折號
    for f, gs in out.items():
        i1 = G.char_index("一")
        real = {g for g, v in gs.items() if v["char"] == "一" and int(g) - i1 in families.get(f, ())}
        for g, v in gs.items():
            if v["char"] == "一" and real and g not in real:
                v.update({"char": "－", "how": "dash", "vote_top": "一"})
    dest = G.CIDMAPS / f"{year}.json"
    dest.write_text(json.dumps({"year": year, "pdf": Path(pdf_rel).name, "ocr": Path(ocr_rel).name,
                                "fonts": {f: dict(sorted(v.items(), key=lambda x: int(x[0])))
                                          for f, v in out.items()}},
                               ensure_ascii=False, indent=1), encoding="utf-8")
    uses = collections.Counter()
    for (f, g), n in counts.items():
        uses[out[f][str(g)]["how"]] += n
    print(f"  字形：{dict(stats)}；使用次數：{dict(uses)} → {dest.name}")


if __name__ == "__main__":
    main()
