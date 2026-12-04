"""補產生原稿頁面圖的縮圖（data/pages/<年>/<檔名>.thumb.avif，寬 240）。

    python3 pipeline/tools/make_thumbs.py          # 只產生缺少或比原圖舊的縮圖
    python3 pipeline/tools/make_thumbs.py --force  # 全部重產生

新轉的頁（render_pages.py、ocr_abstracts.py）會順便產生縮圖，這支只用來補舊圖。
縮圖由已塗白的原圖縮小而來，能不能公開跟著原圖（upload_pages.py 依 pages.source_of 判斷）。
"""

from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from abec import pages  # noqa: E402


def _one(src: str) -> int:
    return pages.make_thumb(Path(src)).stat().st_size


def main() -> None:
    force = "--force" in sys.argv
    srcs = [p for p in sorted(pages.OUT.rglob("*.avif")) if not pages.is_thumb(p.name)]
    todo = [str(p) for p in srcs
            if force or not (t := pages.thumb_path(p)).exists() or t.stat().st_mtime < p.stat().st_mtime]
    total = 0
    with ProcessPoolExecutor() as ex:
        for k, n in enumerate(ex.map(_one, todo, chunksize=16), 1):
            total += n
            if k % 500 == 0:
                print(f"  {k}/{len(todo)}", flush=True)
    print(f"原圖 {len(srcs)} 張；產生縮圖 {len(todo)} 張（{total / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
