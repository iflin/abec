"""口述歷史的「原音」音軌：只剪出文字稿有收錄的內容，依文字稿的段落順序接成一條音軌。

    python3 pipeline/tools/build_oral_audio.py            # 產生全部音軌與時間對照表
    python3 pipeline/tools/build_oral_audio.py li         # 只做李玲玲
    python3 pipeline/tools/build_oral_audio.py --dry-run  # 只列出要剪的時段

為什麼要剪：文字稿略去了與主題無關、不宜公開或涉及第三方而未經查證的內容，原始錄音／影片不能直接公開。
沒有出現在文字稿裡的內容一律不放；段落中有「……」（略去內容）的整段不放原音。

兩種文字稿：
  - 時間碼（林曜松，一段長錄音）：段落末尾的〔mm:ss–mm:ss〕就是要剪的時段。
  - 片段（李玲玲，6 段短影片）：段落只標〔片段 n〕，而且整理時調整過句子順序。
    這裡用語音辨識（whisper.cpp 的 whisper-cli，結果快取在 data/audio/.asr/）找出每一句在影片中的位置，
    逐句剪出、依文字稿的句子順序接起來；在影片裡相連的句子合成一段。對不上的句子會列出來、不放原音。

輸出：
  - data/audio/oral-<代號>-<內容雜湊>.m4a（私有資料夾；正式部署時由 upload_pages.py 上傳 R2，
    本機預覽時由 site/scripts/audio.mjs 複製到 site/public/audio/）
  - site/src/data/oral-<代號>-audio.json：檔名、長度、每段文字（p＝正文中第幾個有標記的段落）在新音軌上的位置、
    「引句」各句的播放位置

剪接規則：
  - 相鄰兩段在原始檔裡也相連（間隔 2 秒內）或重疊：接成連續的一段，不加停頓（重疊時前段截到後段起點）
  - 不相連：前段多留 0.4 秒、後段提前 0.15 秒，各自淡入淡出，中間停 0.7 秒（同一段文字裡的兩句停 0.35 秒）
  - 整條音軌做音量標準化（loudnorm），並濾掉 80 Hz 以下的低頻雜音
時間碼只到秒、語音辨識的斷句也不精確，段落邊界可能多出或少掉半個字：正式公開前請整條聽過一次。
"""

from __future__ import annotations

import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from abec import config  # noqa: E402

SITE_DATA = config.REPO / "site" / "src" / "data"
OUT = config.REPO / "data" / "audio"
ASR = OUT / ".asr"
WHISPER_MODEL = Path(os.environ.get("WHISPER_MODEL", Path.home() / "Library/Caches/whisper-models/ggml-large-v3-turbo.bin"))

_LI = "../舊筆電資料/王老師給的訪問影片/李玲玲/video-{}.mp4"
SOURCES = {
    # files：原始檔；{raw} 代表 pipeline/config.toml 的 [sources] raw_main，其他相對於 repo
    "lin": {"md": "oral-lin.md", "kind": "timecode", "files": ["{raw}/訪問錄音/2018-05-01_林曜松訪問.wav"]},
    # 〔片段 n〕＝依檔名（拍攝時間）排序的第 n 段影片
    "li": {"md": "oral-li.md", "kind": "clips",
           "files": [_LI.format(t) for t in (1533916752, 1533916808, 1533916849, 1533916906, 1533916918, 1533916995)]},
}

GAP = 0.7        # 不相連的兩段之間的停頓（秒）
GAP_IN = 0.35    # 同一段文字裡、不相連的兩句之間的停頓
JOIN = 2.0       # 間隔在這以內視為相連
PAD_END = 0.4
PAD_START = 0.15
FADE = 0.12
MIN_SCORE = 0.35  # 逐句對齊的最低相似度（字的二元組 F1）
TC = re.compile(r"〔(\d{1,2}):(\d{2})–(\d{1,2}):(\d{2})〕")
TAG = re.compile(r"〔(?:\d{1,2}:\d{2}(?:–\d{1,2}:\d{2})?|片段 \d+)〕")
CLIP = re.compile(r"〔片段 (\d+)〕")


def sec(mmss: str) -> float:
    m, s = mmss.split(":")
    return int(m) * 60 + int(s)


def parse(md: str) -> tuple[list[str], list[str]]:
    """正文中有時間標記的段落（順序與頁面 lib/oral.ts 的 parseOral 相同），以及「引句」各句。"""
    body, _, q = md.partition("\n## 引句")
    paras = [p.replace("\n", "") for p in re.split(r"\n{2,}", body)
             if not p.startswith(("#", ">")) and TAG.search(p)]
    quotes = [re.sub(r"^\d+\.\s*", "", line) for line in q.splitlines() if re.match(r"^\d+\.\s", line)]
    return paras, quotes


# ---- 語音辨識與逐句對齊（片段型） ----

_cc = None


def norm(s: str) -> str:
    global _cc
    if _cc is None:
        import opencc  # whisper 偶爾輸出簡體字
        _cc = opencc.OpenCC("s2t")
    return re.sub(r"[\W_]", "", _cc.convert(TAG.sub("", s)))


def bigrams(s: str) -> collections.Counter:
    return collections.Counter(s[i:i + 2] for i in range(len(s) - 1))


def asr(key: str, i: int, src: Path) -> list[tuple[float, float, str]]:
    """原始檔的語音辨識結果（短句與時間），快取在 data/audio/.asr/。"""
    ASR.mkdir(parents=True, exist_ok=True)
    out = ASR / f"{key}-{i + 1}"
    if not out.with_suffix(".json").exists():
        if not WHISPER_MODEL.exists():
            sys.exit(f"找不到 whisper 模型 {WHISPER_MODEL}（可用環境變數 WHISPER_MODEL 指定）")
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "a.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", "16000", "-ac", "1", str(wav)], check=True)
            subprocess.run(["whisper-cli", "-m", str(WHISPER_MODEL), "-l", "zh", "-ml", "12", "-sow", "-oj", "-np",
                            "-of", str(out), str(wav)], check=True, capture_output=True)
    d = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))["transcription"]
    return [(x["offsets"]["from"] / 1000, x["offsets"]["to"] / 1000, norm(x["text"])) for x in d]


def align(text: str, segs: list[tuple[float, float, str]], max_span: int = 10) -> tuple[float, float, float]:
    """一句話在辨識結果中最相似的連續短句：回傳（相似度, 起, 迄）。"""
    P = bigrams(norm(text))
    best = (0.0, 0.0, 0.0)
    for i in range(len(segs)):
        W: collections.Counter = collections.Counter()
        for j in range(i, min(len(segs), i + max_span)):
            W += bigrams(segs[j][2])
            f = 2 * sum((P & W).values()) / ((sum(P.values()) + sum(W.values())) or 1)
            if f > best[0]:
                best = (f, segs[i][0], segs[j][1])
    return best


def sentences(para: str) -> list[str]:
    parts = [s for s in re.split(r"(?<=[。！？；])", TAG.sub("", para)) if s.strip()]
    out: list[str] = []
    for s in parts:  # 太短的句子併入下一句，對齊比較穩
        if out and len(norm(out[-1])) < 6:
            out[-1] += s
        else:
            out.append(s)
    return out


# ---- 剪接 ----

def pieces_timecode(paras: list[str]) -> list[dict]:
    out = []
    for k, para in enumerate(paras):
        if "……" in para:  # 段落中有略去的內容：被略去的話就在這個時段裡，整段不放原音
            print("  略過（段落內有略去的內容）：", "、".join(m[0] for m in TC.finditer(para)))
            continue
        for m in TC.finditer(para):
            out.append({"p": k, "label": f"{m[1]}:{m[2]}–{m[3]}:{m[4]}", "f": 0,
                        "a": float(sec(f"{m[1]}:{m[2]}")), "b": float(sec(f"{m[3]}:{m[4]}"))})
    return out


def pieces_clips(paras: list[str], segs: list[list]) -> list[dict]:
    out = []
    for k, para in enumerate(paras):
        m = CLIP.search(para)
        if not m:
            continue
        if "……" in para:
            print(f"  略過（段落內有略去的內容）：第 {k + 1} 段")
            continue
        f = int(m[1]) - 1
        mine: list[dict] = []
        for s in sentences(para):
            score, a, b = align(s, segs[f])
            if score < MIN_SCORE:
                print(f"  對不上，不放原音（{score:.2f}）：{s[:30]}")
                continue
            prev = mine[-1] if mine else None
            if prev and prev["a"] <= a and b <= prev["b"] + 0.5:
                continue                              # 已包含在前一段裡
            if prev and (-0.5 <= a - prev["b"] <= 1.5 or prev["a"] < a < prev["b"]):
                prev["b"] = max(prev["b"], b)         # 在影片中緊接著前一句
                continue
            mine.append({"p": k, "label": f"片段 {f + 1}", "f": f, "a": a, "b": b})
        out += mine
    return out


def plan(pieces: list[dict], totals: list[float]) -> list[list[dict]]:
    """把文字稿順序的片段分成「連續播放」的組；組內的片段在原始檔中相連。"""
    groups: list[list[dict]] = []
    for r in pieces:
        r = dict(r)
        prev = groups[-1][-1] if groups else None
        same = prev is not None and prev["f"] == r["f"]
        if same and prev["a"] < r["a"] < prev["b"]:
            prev["b"] = r["a"]               # 重疊：前段截到後段起點
            groups[-1].append(r)
        elif same and 0 <= r["a"] - prev["b"] <= JOIN:
            prev["b"] = r["a"]               # 幾乎相連：把中間的空隙一起放進來
            groups[-1].append(r)
        else:
            groups.append([r])
    for g in groups:                         # 組的頭尾留一點餘裕，避免切到字
        g[0]["a"] = max(0.0, g[0]["a"] - PAD_START)
        g[-1]["b"] = min(totals[g[-1]["f"]], g[-1]["b"] + PAD_END)
    return groups


def probe_duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def build(key: str, dry: bool):
    src = SOURCES[key]
    raw_main = config.load()["sources"]["raw_main"]
    files = [config.path(f.replace("{raw}", raw_main)) for f in src["files"]]
    for f in files:
        if not f.exists():
            sys.exit(f"找不到原始檔：{f}")
    totals = [probe_duration(f) for f in files]
    paras, quotes = parse((SITE_DATA / src["md"]).read_text(encoding="utf-8"))
    segs = [asr(key, i, f) for i, f in enumerate(files)] if src["kind"] == "clips" else []
    pieces = pieces_timecode(paras) if src["kind"] == "timecode" else pieces_clips(paras, segs)
    groups = plan(pieces, totals)

    def gap(gi: int) -> float:
        if gi == len(groups) - 1:
            return 0.0
        return GAP_IN if groups[gi + 1][0]["p"] == groups[gi][-1]["p"] else GAP

    # 新音軌上的位置
    t = 0.0
    clips = []
    for gi, g in enumerate(groups):
        for r in g:
            clips.append({"p": r["p"], "label": r["label"], "f": r["f"], "src": [round(r["a"], 2), round(r["b"], 2)],
                          "at": round(t + (r["a"] - g[0]["a"]), 2), "end": round(t + (r["b"] - g[0]["a"]), 2)})
        t += g[-1]["b"] - g[0]["a"] + gap(gi)

    # 引句的播放位置：找到它在原始檔中的時間，再換算到新音軌（必須落在已收錄的片段裡）
    def locate(f: int, a: float, b: float):
        c = next((c for c in clips if c["f"] == f and c["src"][0] <= a and b <= c["src"][1] + 1), None)
        return round(c["at"] + a - c["src"][0], 2) if c else None
    qat = []
    for q in quotes:
        m = TAG.search(q)
        if not m:
            qat.append(None)
        elif (cm := CLIP.search(q)):
            f = int(cm[1]) - 1
            score, a, b = align(q, segs[f])
            qat.append(locate(f, a, b) if score >= MIN_SCORE else None)
        else:
            ts = re.findall(r"\d{1,2}:\d{2}", m[0])
            qat.append(locate(0, sec(ts[0]), sec(ts[-1])))

    kept = sum(g[-1]["b"] - g[0]["a"] for g in groups)
    print(f"{key}：{len(paras)} 個段落 → {len(pieces)} 個片段、{len(groups)} 組連續播放；"
          f"原音 {kept / 60:.1f} 分鐘（原始 {sum(totals) / 60:.1f} 分鐘），新音軌約 {t / 60:.1f} 分鐘；"
          f"引句 {sum(x is not None for x in qat)}/{len(quotes)} 句可播放")
    if dry:
        for g in groups:
            print("  ", " + ".join(f"[{r['p']}]{r['label']}" for r in g), f"（檔 {g[0]['f'] + 1}：{g[0]['a']:.2f}–{g[-1]['b']:.2f}）")
        return

    parts = []
    for i, g in enumerate(groups):
        a, b = g[0]["a"], g[-1]["b"]
        d = b - a
        f = f"[{g[0]['f']}:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS," \
            f"aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=mono," \
            f"afade=t=in:d={FADE},afade=t=out:st={d - FADE:.3f}:d={FADE}"
        if gap(i):
            f += f",apad=pad_dur={gap(i)}"
        parts.append(f + f"[s{i}]")
    graph = ";".join(parts) + ";" + "".join(f"[s{i}]" for i in range(len(groups))) + \
        f"concat=n={len(groups)}:v=0:a=1,highpass=f=80,loudnorm=I=-18:TP=-1.5:LRA=11,aresample=22050[out]"

    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / f"oral-{key}.tmp.m4a"
    inputs = [x for f in files for x in ("-i", str(f))]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[out]",
                    "-ac", "1", "-c:a", "aac", "-b:a", "40k", "-movflags", "+faststart",
                    "-metadata", f"title={src['md']}", str(tmp)], check=True)
    h = hashlib.sha256(tmp.read_bytes()).hexdigest()[:10]
    name = f"oral-{key}-{h}.m4a"
    for old in OUT.glob(f"oral-{key}-*.m4a"):
        old.unlink()
    tmp.rename(OUT / name)
    dur = probe_duration(OUT / name)
    meta = {"file": f"audio/{name}", "duration": round(dur, 2), "bytes": (OUT / name).stat().st_size,
            "clips": clips, "quotes": qat}
    (SITE_DATA / f"oral-{key}-audio.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"  → data/audio/{name}（{meta['bytes'] / 1e6:.1f} MB，{dur / 60:.1f} 分鐘；計算值 {t / 60:.2f} 分鐘）")


if __name__ == "__main__":
    keys = [a for a in sys.argv[1:] if not a.startswith("-")] or list(SOURCES)
    for k in keys:
        build(k, "--dry-run" in sys.argv)
