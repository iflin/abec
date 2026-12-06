// 社群分享圖（og:image，1200×630）：用 Satori 排版成 SVG，resvg 轉點陣，sharp 壓成 JPEG。
// - 每篇發表：標本卡樣式（典藏編號、分類群剪影、題目、作者、年份與形式）。只用公開的詮釋資料，不含摘要。
// - 每屆、每個分類群各一張；其餘頁面用預設圖（Blender 主視覺 public/og/keyvisual.webp 疊上站名）。
// 輸出到 dist/og/（正式部署且設了 PAGES_ORIGIN 時，單篇的圖改輸出到 data/og/p/，由 upload_pages.py 上傳 R2）；以內容雜湊快取在 node_modules/.cache/og/，資料沒變的圖不重算。
// 頁面的 og:image 路徑規則寫在 src/lib/og.ts，兩邊要一致。
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { availableParallelism } from "node:os";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import satori from "satori";
import { Resvg } from "@resvg/resvg-js";
import sharp from "sharp";
import { TAXA, TAXA_ORDER, TAXON_DARK, taxonSvg } from "../src/lib/taxa.ts";

const root = new URL("../", import.meta.url);
const data = new URL("../data/", root);
const out = new URL("dist/og/", root);
const cache = new URL("node_modules/.cache/og/", root);
mkdirSync(out, { recursive: true });
mkdirSync(cache, { recursive: true });

const R2_MODE = process.env.DEPLOY === "1" && !!process.env.PAGES_ORIGIN; // 與 src/lib/og.ts 一致
const VERSION = "2"; // 改版面時加一，讓快取全部失效
const W = 1200, H = 630;
// 與網站預設的「夜間森林」主題一致（src/styles/global.css :root）
const C = { bg: "#0d1b24", surface: "#14283a", text: "#e6f0f3", text2: "#9fb8c4", label: "#ff9e7d", line: "#22394a", accent: "#5cc8d0" };
const taxonColor = (key) => (TAXA_ORDER.includes(key) ? TAXON_DARK[TAXA_ORDER.indexOf(key)] : C.label);
const TYPE_LABEL = { oral: "口頭報告", poster: "海報", keynote: "專題演講", unknown: "形式未定" };
const SITE = "動物行為暨生態研討會資料庫";

// ---- 字型：fontsource 的 woff（Satori 不支援 woff2），依 unicode-range 只載入用到的區塊 ----
function fontFamily(pkg, family, weight) {
  const css = readFileSync(new URL(`node_modules/@fontsource/${pkg}/${weight}.css`, root), "utf-8");
  const chunks = [];
  for (const m of css.matchAll(/url\(\.\/files\/([^)]+?\.woff)\) format\('woff'\);\s*unicode-range: ([^;]+);/g)) {
    const ranges = m[2].split(",").map((r) => {
      const [a, b] = r.trim().replace(/^U\+/i, "").split("-");
      return [parseInt(a, 16), parseInt(b ?? a, 16)];
    });
    chunks.push({ file: m[1], ranges, data: null });
  }
  return { pkg, family, weight, chunks };
}
const FONTS = [
  fontFamily("noto-serif-tc", "Serif", 700),
  fontFamily("noto-sans-tc", "Sans", 400),
  fontFamily("ibm-plex-mono", "Mono", 500),
];
// 同名的多個字型區塊，Satori 不會逐字退回到其他區塊，所以每個區塊取不同名稱（Serif-12），
// 再把節點上的 fontFamily 換成這些名稱的清單。
function fontsFor(text) {
  const cps = new Set([...text].map((c) => c.codePointAt(0)));
  const list = [], families = {};
  for (const f of FONTS) {
    families[f.family] = [];
    f.chunks.forEach((ch, i) => {
      if (![...cps].some((cp) => ch.ranges.some(([a, b]) => cp >= a && cp <= b))) return;
      ch.data ??= readFileSync(new URL(`node_modules/@fontsource/${f.pkg}/files/${ch.file}`, root));
      list.push({ name: `${f.family}-${i}`, data: ch.data, weight: f.weight, style: "normal" });
      families[f.family].push(`${f.family}-${i}`);
    });
  }
  // 等寬字型沒有中文：中文字退回黑體
  families.Mono.push(...families.Sans);
  // 罕用字：退回系統字型子集（見 pipeline/tools/og_fallback_font.py）
  if ([...cps].some((cp) => MISSING.has(cp))) {
    for (const [fam, kind] of [["Serif", "serif"], ["Sans", "sans"], ["Mono", "sans"]]) {
      if (!FALLBACK[kind]) continue;
      if (!list.some((f) => f.name === `Fallback-${kind}`)) list.push({ name: `Fallback-${kind}`, data: FALLBACK[kind], weight: 400, style: "normal" });
      families[fam].push(`Fallback-${kind}`);
    }
  }
  return { list, families };
}
function useFamilies(node, families) {
  if (!node || typeof node !== "object") return node;
  const style = node.props.style?.fontFamily ? { ...node.props.style, fontFamily: families[node.props.style.fontFamily].join(", ") } : node.props.style;
  const ch = node.props.children;
  return { ...node, props: { ...node.props, style, children: Array.isArray(ch) ? ch.map((c) => useFamilies(c, families)) : useFamilies(ch, families) } };
}

// ---- 小工具：用物件寫 Satori 的節點（不需要 JSX）----
// 沒有子節點時不能給空陣列（Satori 會當成多個子節點而要求 display: flex）
const h = (type, style, ...children) => {
  const ch = children.flat().filter((c) => c !== null && c !== false && c !== undefined && c !== "");
  return { type, props: { style, children: ch.length === 0 ? undefined : ch.length === 1 ? ch[0] : ch } };
};
const icon = (key, size, color) => ({
  type: "img",
  props: {
    width: size, height: size,
    src: "data:image/svg+xml;base64," + Buffer.from(
      taxonSvg(key, size).replace(/currentColor/g, color).replace(/<title>.*?<\/title>/, "").replace(/ role="img" aria-label="[^"]*"/, "")
        .replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" '), // 當圖片載入時必須有 xmlns
    ).toString("base64"),
  },
});
const clip = (s, n) => ([...s].length > n ? [...s].slice(0, n - 1).join("") + "⋯" : s);
// 中文依詞斷行：詞與詞之間插入零寬空格，配合 wordBreak: keep-all（規則同 src/lib/typeset.ts）
const CJK = /[\u3400-\u9fff\uf900-\ufaff]/;
const seg = new Intl.Segmenter("zh-Hant", { granularity: "word" });
function words(text) {
  const units = [];
  for (const { segment: p } of seg.segment(text)) {
    const single = p.length === 1 && CJK.test(p);
    const last = units[units.length - 1];
    if (single && last?.singles && last.s.length < 4) last.s += p;
    else units.push({ s: p, singles: single });
  }
  // 每個詞是一個 flex 項目，標題只會在項目之間換行；空白改成固定寬度的間隔，標點黏在前一個詞後面
  const items = [];
  for (const u of units) {
    if (/^\s+$/.test(u.s)) { items.push(h("span", { width: "0.28em" })); continue; }
    const prev = items[items.length - 1];
    if (prev && typeof prev.props.children === "string" && /^[，、。：；）」』！？,.:;)]/.test(u.s)) {
      items[items.length - 1] = h("span", {}, prev.props.children + u.s);
    } else items.push(h("span", {}, u.s));
  }
  return items;
}
const titleSize = (t) => { const n = [...t].length; return n <= 22 ? 60 : n <= 36 ? 52 : n <= 54 ? 44 : 38; };

/** 標本卡外框：紙面底、赭紅細框、左上打孔、右下站名 */
function frame(children) {
  return h("div", { width: W, height: H, display: "flex", background: C.bg, padding: 40, fontFamily: "Sans", color: C.text },
    h("div", {
      display: "flex", flexDirection: "column", flex: 1, position: "relative",
      background: C.surface, border: `2px solid ${C.label}`, borderRadius: 6, padding: "40px 56px 34px 60px",
      boxShadow: "0 18px 30px -22px rgba(31,58,46,.6)",
    },
      h("div", { position: "absolute", top: 18, left: 18, width: 16, height: 16, borderRadius: 8, border: `2px solid ${C.label}` }),
      ...children,
      h("div", { position: "absolute", right: 56, bottom: 30, display: "flex", alignItems: "center", gap: 10, fontSize: 22, color: C.text2 },
        h("div", { width: 10, height: 10, borderRadius: 5, background: C.label }), SITE),
    ));
}
const catalogRow = (left, right) => h("div", {
  display: "flex", justifyContent: "space-between", fontFamily: "Mono", fontSize: 26, letterSpacing: 3, color: C.text,
  borderBottom: `2px dashed ${C.line}`, paddingBottom: 14, marginBottom: 30,
}, left, h("span", { color: C.text2, fontSize: 22 }, right));

function paperCard(p, no, total, conf) {
  const authors = p.authors.map((a) => a.name);
  const au = authors.length > 5 ? authors.slice(0, 5).join("、") + ` 等 ${authors.length} 人` : authors.join("、");
  const meta = [String(p.year), TYPE_LABEL[p.type], ...(p.taxa ?? []).slice(0, 2).map((t) => TAXA[t]), conf?.site].filter(Boolean);
  return frame([
    catalogRow(`CABE · ${p.id.replace("-", " · ")}`, `N° ${no} / ${total}`),
    h("div", { display: "flex", gap: 44, flex: 1 },
      h("div", { display: "flex", paddingTop: 6 }, icon(p.taxa_primary, 150, taxonColor(p.taxa_primary))),
      h("div", { display: "flex", flexDirection: "column", flex: 1 },
        h("div", { fontFamily: "Serif", fontWeight: 700, fontSize: titleSize(p.title), lineHeight: 1.28, display: "flex", flexWrap: "wrap" }, ...words(clip(p.title, 90))),
        h("div", { fontSize: 26, color: C.text2, marginTop: 20, display: "flex", lineHeight: 1.45 }, clip(au, 70)),
      )),
    h("div", { display: "flex", gap: 14, fontSize: 22, color: C.label, fontFamily: "Mono" }, meta.join(" ・ ")),
  ]);
}

function confCard(c, n) {
  return frame([
    catalogRow(`CABE · ${c.year}`, c.edition ? `第 ${c.edition} 屆` : ""),
    h("div", { display: "flex", flexDirection: "column", flex: 1, justifyContent: "center" },
      h("div", { fontFamily: "Serif", fontWeight: 700, fontSize: 132, lineHeight: 1 }, String(c.year)),
      h("div", { fontFamily: "Serif", fontWeight: 700, fontSize: 40, marginTop: 18 }, clip(c.name ?? "動物行為暨生態研討會", 26)),
      h("div", { fontSize: 28, color: C.text2, marginTop: 14 }, [c.city, c.site].filter(Boolean).join("・") || "地點待確認"),
    ),
    h("div", { display: "flex", fontSize: 24, color: C.label, fontFamily: "Mono" }, n ? `${n} 篇發表` : "僅有掃描檔"),
  ]);
}

function taxonCard(key, n) {
  return frame([
    catalogRow("CABE · TAXA", "分類群"),
    h("div", { display: "flex", alignItems: "center", gap: 56, flex: 1 },
      icon(key, 230, taxonColor(key)),
      h("div", { display: "flex", flexDirection: "column" },
        h("div", { fontFamily: "Serif", fontWeight: 700, fontSize: 96 }, TAXA[key]),
        h("div", { fontSize: 30, color: C.text2, marginTop: 12 }, `歷屆 ${n.toLocaleString()} 篇相關發表`),
      )),
  ]);
}

function defaultCard(bgData, n, years) {
  return h("div", { width: W, height: H, display: "flex", position: "relative", fontFamily: "Sans", color: "#e6f0f3", background: "#0d1b24" },
    { type: "img", props: { src: bgData, width: W, height: H, style: { position: "absolute", top: 0, left: 0 } } },
    h("div", { display: "flex", flexDirection: "column", justifyContent: "center", padding: "0 0 0 72px", width: 620 },
      h("div", { fontFamily: "Mono", fontSize: 24, letterSpacing: 4, color: "#c2a14d" }, `${years[0]}–${years[1]}`),
      h("div", { fontFamily: "Serif", fontWeight: 700, fontSize: 64, lineHeight: 1.2, marginTop: 18 }, "臺灣動物行為暨生態研討會"),
      h("div", { fontFamily: "Serif", fontWeight: 700, fontSize: 64, lineHeight: 1.2, color: "#5cc8d0" }, "歷屆資料庫"),
      h("div", { fontSize: 26, color: "#a9bdb2", marginTop: 26, lineHeight: 1.5 }, `${n.toLocaleString()} 篇發表・題目、作者、單位與摘要，可搜尋、可瀏覽`),
    ));
}

// ---- 產生 ----
async function render(name, node, textForFonts) {
  const key = keyOf(node);
  const cached = new URL(`${key}.jpg`, cache);
  const dest = new URL(name, R2_MODE && name.startsWith("p/") ? new URL("og/", data) : out);
  mkdirSync(new URL("./", dest), { recursive: true });
  if (existsSync(cached)) { cpSync(cached, dest); return false; }
  const { list, families } = fontsFor(textForFonts);
  const svg = await satori(useFamilies(node, families), { width: W, height: H, fonts: list });
  const png = new Resvg(svg, { fitTo: { mode: "width", value: W } }).render().asPng();
  const jpg = await sharp(png).jpeg({ quality: 82, mozjpeg: true }).toBuffer();
  writeFileSync(cached, jpg);
  writeFileSync(dest, jpg);
  return true;
}
const textOf = (node) => (typeof node === "string" ? node : node?.props?.children ? [].concat(node.props.children).map(textOf).join("") : "");

const pres = JSON.parse(readFileSync(new URL("presentations.json", data), "utf-8"));
const confs = JSON.parse(readFileSync(new URL("conferences.json", data), "utf-8"));
const confBy = new Map(confs.map((c) => [c.year, c]));
const byYear = new Map();
for (const p of pres) byYear.set(p.year, [...(byYear.get(p.year) ?? []), p]);

const jobs = [];
for (const list of byYear.values()) {
  list.forEach((p, i) => jobs.push([`p/${p.id}.jpg`, paperCard(p, i + 1, list.length, confBy.get(p.year))]));
}
for (const c of confs) jobs.push([`conferences/${c.year}.jpg`, confCard(c, byYear.get(c.year)?.length ?? 0)]);
const taxaCount = new Map();
for (const p of pres) for (const t of p.taxa ?? []) taxaCount.set(t, (taxaCount.get(t) ?? 0) + 1);
for (const k of Object.keys(TAXA)) jobs.push([`taxa/${k}.jpg`, taxonCard(k, taxaCount.get(k) ?? 0)]);
const kv = await sharp(readFileSync(new URL("public/og/keyvisual.webp", root))).resize(W, H).jpeg({ quality: 88 }).toBuffer();
const years = [Math.min(...confs.map((c) => c.year)), Math.max(...confs.map((c) => c.year))];
jobs.push(["default.jpg", defaultCard(`data:image/jpeg;base64,${kv.toString("base64")}`, pres.length, years)]);

// 找出 Noto TC 子集沒有的字，從系統字型抽出退回字型（沒有 macOS 字型或 Python 時，這些字會畫成方框）
const covered = (cp) => cp < 0x80 || FONTS.slice(0, 2).some((f) => f.chunks.some((ch) => ch.ranges.some(([a, b]) => cp >= a && cp <= b)));
const MISSING = new Set();
for (const [, node] of jobs) for (const c of textOf(node)) { const cp = c.codePointAt(0); if (!covered(cp)) MISSING.add(cp); }
const FALLBACK = {};
if (MISSING.size) {
  const chars = String.fromCodePoint(...[...MISSING].sort((a, b) => a - b));
  const dir = new URL(`fallback-${createHash("sha1").update(chars).digest("hex").slice(0, 10)}/`, cache);
  if (!existsSync(new URL("fallback-sans.ttf", dir))) {
    const py = new URL("../pipeline/.venv/bin/python", root);
    const r = spawnSync(existsSync(py) ? fileURLToPath(py) : "python3", [fileURLToPath(new URL("../pipeline/tools/og_fallback_font.py", root)), fileURLToPath(dir), chars], { encoding: "utf-8" });
    if (r.status !== 0) console.warn("無法產生缺字退回字型（需要 macOS 與 fontTools）：", (r.stderr || "").trim().split("\n").pop());
  }
  for (const kind of ["serif", "sans"]) {
    const f = new URL(`fallback-${kind}.ttf`, dir);
    if (existsSync(f)) FALLBACK[kind] = readFileSync(f);
  }
  if (!process.env.OG_SHARD) console.log(`缺字 ${MISSING.size} 個：${chars}${FALLBACK.sans ? "（已用系統字型補上）" : ""}`);
}

// OG_ONLY=正規表示式：只產生符合的檔名（調版面時用）
if (process.env.OG_ONLY) jobs.splice(0, jobs.length, ...jobs.filter(([n]) => new RegExp(process.env.OG_ONLY).test(n)));
// 第一次建置要畫五千多張：拆成多個子行程平行處理（OG_SHARD=序號/總數）；之後多半命中快取，直接在本行程處理。
const keyOf = (node) => createHash("sha1").update(VERSION + JSON.stringify(node)).digest("hex").slice(0, 16);
const t0 = Date.now();
const shard = process.env.OG_SHARD?.split("/").map(Number);
const mine = shard ? jobs.filter((_, k) => k % shard[1] === shard[0]) : jobs;
const todo = shard ? mine.length : mine.filter(([, node]) => !existsSync(new URL(`${keyOf(node)}.jpg`, cache))).length;
let made = 0;
if (!shard && todo > 150) {
  const n = Math.max(2, Math.min(10, availableParallelism() - 2));
  const runs = await Promise.all(Array.from({ length: n }, (_, k) => new Promise((resolve) => {
    const child = spawn(process.execPath, [fileURLToPath(import.meta.url)], { env: { ...process.env, OG_SHARD: `${k}/${n}` }, stdio: ["ignore", "pipe", "inherit"] });
    let out = "";
    child.stdout.on("data", (d) => (out += d));
    child.on("close", (code) => resolve({ code, made: Number(out.match(/OG_MADE=(\d+)/)?.[1] ?? 0) }));
  })));
  if (runs.some((r) => r.code !== 0)) process.exit(1);
  made = runs.reduce((a, r) => a + r.made, 0);
} else {
  try {
    for (const [name, node] of mine) if (await render(name, node, textOf(node) + "0123456789·・⋯ N°")) made++;
  } catch (e) {
    console.error("產生分享圖失敗：", String(e.message).slice(0, 400));
    process.exit(1);
  }
}
if (shard) console.log(`OG_MADE=${made}`);
else console.log(`分享圖：${jobs.length} 張（新產生 ${made} 張，${((Date.now() - t0) / 1000).toFixed(1)} 秒）→ dist/og/`);
