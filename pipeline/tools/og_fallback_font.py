"""分享圖的缺字退回字型：fontsource 的 Noto TC 子集沒有收錄少數罕用字（如「鰏」「溞」）與希臘字母。
從 macOS 內建字型抽出只含這些字的子集（TTF），供 site/scripts/og.mjs 排版時退回使用。
產物只放在 node_modules/.cache，不進 repo、不部署（系統字型不可再散布，只用來畫進圖片）。

用法（由 og.mjs 呼叫）：python og_fallback_font.py <輸出資料夾> <字元>
輸出：fallback-serif.ttf、fallback-sans.ttf
"""

from __future__ import annotations

import sys
from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTCollection

SOURCES = {
    "serif": ("/System/Library/Fonts/Supplemental/Songti.ttc", "Songti TC Bold"),
    "sans": ("/System/Library/Fonts/STHeiti Medium.ttc", "Heiti TC Medium"),
}


def main():
    out, chars = Path(sys.argv[1]), sys.argv[2]
    out.mkdir(parents=True, exist_ok=True)
    for kind, (path, name) in SOURCES.items():
        if not Path(path).exists():
            print(f"找不到 {path}，略過")
            continue
        font = next(f for f in TTCollection(path).fonts if f["name"].getDebugName(4) == name)
        opts = Options()
        opts.layout_features = []
        opts.notdef_outline = False
        opts.name_IDs = ["*"]
        sub = Subsetter(opts)
        sub.populate(text=chars)
        sub.subset(font)
        font.save(out / f"fallback-{kind}.ttf")
    print("ok")


if __name__ == "__main__":
    main()
