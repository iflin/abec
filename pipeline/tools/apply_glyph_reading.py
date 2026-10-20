"""把字形圖表的判讀結果寫進 cidmaps/<年>.overrides.json：

    python3 pipeline/tools/apply_glyph_reading.py 2011 判讀.tsv [--by vision]

判讀.tsv 每行「圖表編號<TAB>字[<TAB>說明]」，編號對應 pipeline/.glyph_sheets/<年>/index.tsv。
只處理 kind = glyph 的項目（人名列只供核對）。與自動結果相同者也寫入（代表已確認）。
"""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from abec import config  # noqa: E402
from abec.sources import pdfglyph as G  # noqa: E402


def main():
    year, reading = int(sys.argv[1]), Path(sys.argv[2])
    by = sys.argv[sys.argv.index("--by") + 1] if "--by" in sys.argv else "vision"
    index = {r["no"]: r for r in csv.DictReader(
        (config.PIPELINE / ".glyph_sheets" / str(year) / "index.tsv").open(encoding="utf-8"), delimiter="\t")}
    dest = G.CIDMAPS / f"{year}.overrides.json"
    data = json.loads(dest.read_text(encoding="utf-8")) if dest.exists() else {"year": year, "fonts": {}}
    changed = confirmed = 0
    for line in reading.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        no, ch = parts[0], parts[1]
        note = parts[2] if len(parts) > 2 else ""
        r = index[no]
        if r["kind"] != "glyph":
            continue
        entry = {"char": ch, "by": by}
        if ch != r["now"]:
            entry["auto"] = r["now"]
            changed += 1
        else:
            confirmed += 1
        if note:
            entry["note"] = note
        entry["page"] = int(r["page"])
        data["fonts"].setdefault(r["font"], {})[r["gid"]] = entry
    for f in data["fonts"]:
        data["fonts"][f] = dict(sorted(data["fonts"][f].items(), key=lambda x: int(x[0])))
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{year}：更正 {changed}、確認 {confirmed} → {dest.name}")


if __name__ == "__main__":
    main()
