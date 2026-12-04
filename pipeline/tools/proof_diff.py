"""校對檔與 OCR 底稿的差異（校對時逐處回頭看原稿用）。

    python3 pipeline/tools/proof_diff.py 1998 76        # 一頁
    python3 pipeline/tools/proof_diff.py 1998           # 全部已校對的頁（只列摘要數）

比較的是去掉空白後的文字：校對檔的題目、作者、單位、摘要 vs best.txt 的全文（去掉頁碼、頁首等無法對應的部分會顯示為刪除）。
每處差異列出 OCR 原文 → 校對文字，以及前後文。若同一處四種 Vision 設定中有任何一種與校對文字相同，標「有 OCR 版本支持」；
都不支持的差異最值得再看一次原稿。
"""

from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from abec import config  # noqa: E402
from abec.sources import proof  # noqa: E402

DATA = config.REPO / "data" / "extra"


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _proof_text(p: dict) -> str:
    parts = [p.get("題目", ""), p.get("英文題目", ""), p.get("作者", ""), *p["單位"], *p["摘要"]]
    return _flat("".join(parts))


def _ocr_text(f: Path) -> str:
    t = f.read_text(encoding="utf-8")
    return _flat(t.split("\n---\n", 1)[1] if "\n---\n" in t else t)


def page_diff(year: int, n: int, ctx: int = 6) -> list[str]:
    d = DATA / f"ocr{year}"
    pf = d / "proof" / f"p-{n:03d}.txt"
    p = proof.read_page(pf)
    a = _ocr_text(d / "v2" / f"p-{n:03d}.best.txt")
    b = _proof_text(p)
    alts = [_flat("".join(ln.split("\t", 5)[5] for ln in f.read_text(encoding="utf-8").splitlines() if ln.count("\t") >= 5))
            for f in sorted((d / "v2").glob(f"p-{n:03d}.*-*.tsv"))]
    out = []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        new = b[j1:j2]
        ctx_l, ctx_r = b[max(0, j1 - ctx):j1], b[j2:j2 + ctx]
        backed = bool(new) and any(f"{ctx_l[-2:]}{new}{ctx_r[:2]}" in alt for alt in alts)
        out.append(f"  …{ctx_l}【{a[i1:i2] or '∅'} → {new or '∅'}】{ctx_r}…" + ("　（有 OCR 版本支持）" if backed else ""))
    return out


def main():
    year = int(sys.argv[1])
    pages = [int(x) for x in sys.argv[2:]]
    d = DATA / f"ocr{year}" / "proof"
    if pages:
        for n in pages:
            print(f"p-{n:03d}：")
            print("\n".join(page_diff(year, n)) or "  （與 OCR 底稿相同）")
        return
    for f in sorted(d.glob("p-*.txt")):
        n = int(f.stem.split("-")[1])
        if proof.read_page(f)["類型"].startswith("非摘要"):
            continue
        print(f"p-{n:03d}：{len(page_diff(year, n))} 處差異")


if __name__ == "__main__":
    main()
