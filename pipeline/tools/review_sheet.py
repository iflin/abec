"""產生「待人工確認的原稿頁」檢查頁（本機用，不上傳）。

    python3 pipeline/tools/review_sheet.py
    open data/pages/review.html

沒有文字層的掃描頁（data/pages/redactions.tsv 塗白數 -1）無法自動找出聯絡資訊，要人看過。
檢查頁列出這些頁，每頁標出對應的發表；在頁上逐頁選「可公開」或「有個資」，
按「下載 reviewed.tsv」後把檔案放到 data/pages/reviewed.tsv（已確認的頁會保留在檔案裡）。
勾選狀態只存在瀏覽器（localStorage），重新產生檢查頁不會清掉。
輸出檔在 data/pages/ 底下（不進 git），圖檔以相對路徑引用，不複製也不上傳。
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from abec import config, pages  # noqa: E402

DATA = config.REPO / "data"
OUT = DATA / "pages" / "review.html"
SITE = "https://cabe.tw"
# 初篩時特別註記的頁（顯示在檢查頁上）
NOTES = {
    "pages/1998/0b7b2ede-p027.avif": "掃描很模糊，作者行與單位行難以辨識，請放大細看（必要時找原件重掃）",
}


def main() -> None:
    red = DATA / "pages" / "redactions.tsv"
    todo = sorted(ln.split("\t")[0] for ln in red.read_text(encoding="utf-8").splitlines()
                  if ln.partition("\t")[2].strip() == "-1")
    rev = DATA / "pages" / "reviewed.tsv"
    reviewed = sorted({ln.split("\t")[0].strip() for ln in rev.read_text(encoding="utf-8").splitlines()
                       if ln.strip() and not ln.startswith("#")}) if rev.exists() else []
    recs = json.loads((DATA / "presentations.json").read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in recs}
    owner: dict[str, list[str]] = {}
    for rid, lst in pages.page_refs(recs, config.load()).items():
        for _, _, rel in lst:
            owner.setdefault(rel, []).append(rid)
    items = []
    for rel in todo:
        rids = owner.get(rel, [])
        items.append({
            "rel": rel,
            "src": rel.removeprefix("pages/"),
            "page": int(rel.rsplit("-p", 1)[1].split(".")[0]),
            "note": NOTES.get(rel, ""),
            "recs": [{"id": i, "title": by_id[i].get("title") or by_id[i].get("title_en") or ""} for i in rids],
        })
    OUT.write_text(PAGE.replace("__DATA__", json.dumps({"items": items, "reviewed": reviewed},
                                                       ensure_ascii=False).replace("</", "<\\/"))
                   .replace("__SITE__", html.escape(SITE)), encoding="utf-8")
    print(f"待確認 {len(items)} 頁（其中 {sum(1 for i in items if i['rel'] in reviewed)} 頁已列在 reviewed.tsv）")
    print(f"檢查頁：{OUT}")


PAGE = r"""<!doctype html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>原稿頁人工確認</title>
<style>
  :root { --bg:#f6f4ef; --card:#fff; --ink:#222; --mute:#6b6b6b; --line:#ddd8cc; --ok:#2e7d4f; --bad:#b3261e; --accent:#1d4e89; }
  @media (prefers-color-scheme: dark) { :root { --bg:#1a1a1a; --card:#242424; --ink:#eee; --mute:#a0a0a0; --line:#3a3a3a; --ok:#6fcf97; --bad:#f28b82; --accent:#8ab4f8; } }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.6 "PingFang TC","Microsoft JhengHei",system-ui,sans-serif; }
  header { position:sticky; top:0; z-index:5; background:var(--bg); border-bottom:1px solid var(--line); padding:12px 16px; }
  header .row { display:flex; flex-wrap:wrap; gap:8px 16px; align-items:center; max-width:1200px; margin:0 auto; }
  h1 { font-size:18px; margin:0; }
  .stat b { font-variant-numeric: tabular-nums; }
  .stat .ok { color:var(--ok); } .stat .bad { color:var(--bad); }
  button, select { font:inherit; padding:6px 12px; border-radius:6px; border:1px solid var(--line); background:var(--card); color:var(--ink); cursor:pointer; }
  button.primary { background:var(--accent); color:#fff; border-color:var(--accent); }
  main { max-width:1200px; margin:0 auto; padding:16px; }
  details.how { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:8px 14px; margin-bottom:16px; }
  details.how summary { cursor:pointer; font-weight:600; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(340px, 1fr)); gap:16px; }
  .card { background:var(--card); border:2px solid var(--line); border-radius:8px; overflow:hidden; display:flex; flex-direction:column; }
  .card.ok { border-color:var(--ok); } .card.bad { border-color:var(--bad); }
  .card img { width:100%; aspect-ratio:1273/1753; object-fit:contain; background:#fff; cursor:zoom-in; display:block; }
  .meta { padding:10px 12px; font-size:14px; flex:1; }
  .meta .no { color:var(--mute); font-variant-numeric: tabular-nums; }
  .meta a { color:var(--accent); }
  .meta .note { margin:6px 0 0; color:var(--bad); font-weight:600; }
  .act { display:flex; border-top:1px solid var(--line); }
  .act button { flex:1; border:0; border-radius:0; padding:10px; background:transparent; }
  .act button + button { border-left:1px solid var(--line); }
  .card.ok .act .y { background:var(--ok); color:#fff; }
  .card.bad .act .n { background:var(--bad); color:#fff; }
  .hide-done .card.ok, .hide-done .card.bad { display:none; }
  #zoom { position:fixed; inset:0; background:rgba(0,0,0,.85); display:none; overflow:auto; z-index:10; cursor:zoom-out; }
  #zoom.on { display:block; }
  #zoom img { display:block; max-width:min(1273px, 100%); margin:0 auto; background:#fff; }
  #zoom .bar { position:sticky; top:0; display:flex; justify-content:center; gap:8px; padding:8px; background:rgba(0,0,0,.6); }
  kbd { border:1px solid var(--line); border-radius:4px; padding:0 4px; font-size:13px; }
</style>
</head>
<body>
<header><div class="row">
  <h1>原稿頁人工確認</h1>
  <span class="stat">共 <b id="nAll"></b> 頁｜<span class="ok">可公開 <b id="nOk"></b></span>｜<span class="bad">有個資 <b id="nBad"></b></span>｜未看 <b id="nTodo"></b></span>
  <label><input type="checkbox" id="hideDone"> 只顯示未看的</label>
  <button id="allOk">其餘未看的全部標為可公開</button>
  <button class="primary" id="dl">下載 reviewed.tsv</button>
</div></header>
<main>
<details class="how" open>
  <summary>要看什麼、看完怎麼做</summary>
  <p>這些是 1998 年摘要集的掃描頁，沒有文字層，所以程式無法自動塗白聯絡資訊。請逐頁看有沒有：
    <b>電子郵件、電話或傳真號碼、通訊地址（含門牌、郵遞區號）、身分證字號、手寫簽名</b>。
    作者姓名、服務單位名稱、摘要內文本來就會公開，不算個資。</p>
  <p>點圖可放大（放大後按 <kbd>←</kbd> <kbd>→</kbd> 換頁、<kbd>Y</kbd> 可公開、<kbd>N</kbd> 有個資、<kbd>Esc</kbd> 關閉）。
    勾選會自動存在這個瀏覽器裡。看完按「下載 reviewed.tsv」，把檔案移到 <code>abec-data/data/pages/reviewed.tsv</code>，
    或直接告訴我哪幾頁有個資，我來處理。標「有個資」的頁不會公開。</p>
</details>
<div class="grid" id="grid"></div>
</main>
<div id="zoom"><div class="bar"><button data-z="-1">← 上一頁</button><button data-z="y">可公開 (Y)</button><button data-z="n">有個資 (N)</button><button data-z="1">下一頁 →</button><button data-z="x">關閉</button></div><img alt=""></div>
<script>
const D = __DATA__;
const KEY = "abec-review-v1";
let st = {};
try { st = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch {}
for (const r of D.reviewed) if (!st[r]) st[r] = "ok";
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch {} };
const grid = document.getElementById("grid");
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
D.items.forEach((it, i) => {
  const c = document.createElement("div");
  c.className = "card"; c.dataset.rel = it.rel; c.dataset.i = i;
  const recs = it.recs.length ? it.recs.map((r) => `<a href="__SITE__/p/${esc(r.id)}/" target="_blank" rel="noopener">${esc(r.id)}</a> ${esc(r.title)}`).join("<br>") : "（沒有對應的發表，可能是目錄或附錄頁）";
  c.innerHTML = `<img loading="lazy" src="${esc(it.src)}" alt="第 ${it.page} 頁">
    <div class="meta"><span class="no">#${i + 1}｜PDF 第 ${it.page} 頁</span><br>${recs}${it.note ? `<p class="note">⚠ ${esc(it.note)}</p>` : ""}</div>
    <div class="act"><button class="y">可公開</button><button class="n">有個資</button></div>`;
  grid.appendChild(c);
});
const cards = [...grid.children];
function paint() {
  let ok = 0, bad = 0;
  for (const c of cards) {
    const s = st[c.dataset.rel];
    c.classList.toggle("ok", s === "ok"); c.classList.toggle("bad", s === "bad");
    if (s === "ok") ok++; else if (s === "bad") bad++;
  }
  nAll.textContent = cards.length; nOk.textContent = ok; nBad.textContent = bad; nTodo.textContent = cards.length - ok - bad;
}
function mark(rel, v, toggle = true) { st[rel] = toggle && st[rel] === v ? undefined : v; if (!st[rel]) delete st[rel]; save(); paint(); }
grid.addEventListener("click", (e) => {
  const c = e.target.closest(".card"); if (!c) return;
  if (e.target.classList.contains("y")) mark(c.dataset.rel, "ok");
  else if (e.target.classList.contains("n")) mark(c.dataset.rel, "bad");
  else if (e.target.tagName === "IMG") open(+c.dataset.i);
});
hideDone.addEventListener("change", () => grid.classList.toggle("hide-done", hideDone.checked));
allOk.addEventListener("click", () => {
  const n = cards.filter((c) => !st[c.dataset.rel]).length;
  if (!n || !confirm(`把 ${n} 頁未看的標為「可公開」？請確定都看過了。`)) return;
  for (const c of cards) if (!st[c.dataset.rel]) st[c.dataset.rel] = "ok";
  save(); paint();
});
dl.addEventListener("click", () => {
  const ok = cards.map((c) => c.dataset.rel).filter((r) => st[r] === "ok");
  const bad = cards.map((c) => c.dataset.rel).filter((r) => st[r] === "bad");
  const txt = ["# 人工確認過、可以公開的原稿頁（沒有文字層、無法自動塗白的掃描頁）", `# 產生時間 ${new Date().toISOString()}；有個資不公開 ${bad.length} 頁：${bad.map((r) => r.split("/").pop()).join(" ") || "無"}`, ...ok].join("\n") + "\n";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([txt], { type: "text/tab-separated-values" }));
  a.download = "reviewed.tsv"; a.click(); URL.revokeObjectURL(a.href);
});
const zoom = document.getElementById("zoom"), zimg = zoom.querySelector("img");
let cur = -1;
function open(i) { cur = Math.max(0, Math.min(cards.length - 1, i)); zimg.src = D.items[cur].src; zoom.classList.add("on"); zoom.scrollTop = 0; zimg.alt = `#${cur + 1}`; }
function close() { zoom.classList.remove("on"); cards[cur]?.scrollIntoView({ block: "center" }); }
zoom.addEventListener("click", (e) => {
  const z = e.target.dataset?.z;
  if (z === "y" || z === "n") { mark(D.items[cur].rel, z === "y" ? "ok" : "bad", false); if (cur < cards.length - 1) open(cur + 1); }
  else if (z === "1" || z === "-1") open(cur + +z);
  else if (z === "x" || e.target === zimg || e.target === zoom) close();
});
document.addEventListener("keydown", (e) => {
  if (!zoom.classList.contains("on")) return;
  if (e.key === "Escape") close();
  else if (e.key === "ArrowRight") open(cur + 1);
  else if (e.key === "ArrowLeft") open(cur - 1);
  else if (e.key === "y" || e.key === "Y") { mark(D.items[cur].rel, "ok", false); open(cur + 1); }
  else if (e.key === "n" || e.key === "N") { mark(D.items[cur].rel, "bad", false); open(cur + 1); }
});
paint();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
