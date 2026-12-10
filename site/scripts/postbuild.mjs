// 建置後處理：
// 1. 公開詮釋資料（data/public/）→ dist/download/
// 2. 本機預覽用的原稿頁面圖（data/pages/）→ dist/pages/。
//    正式部署由 Cloudflare R2 提供，所以 DEPLOY=1 時不複製（也避免超過 Pages 的檔案數上限）。
// 2b. 搜尋索引（dist/pagefind/，約 7,200 個檔）：正式部署且設了 PAGES_ORIGIN 時移到 data/pagefind/，
//    由 pipeline/tools/upload_pages.py 上傳 R2（網站從 R2 載入，見 astro.config.mjs）。
import { cpSync, existsSync, readdirSync, rmSync, writeFileSync } from "node:fs";

const data = new URL("../../data/", import.meta.url);
const dist = new URL("../dist/", import.meta.url);

const pub = new URL("public/", data);
if (!existsSync(pub)) {
  console.error("找不到 data/public/（公開下載檔），請先執行 python3 pipeline/build.py");
  process.exit(1);
}
// 資料還在補齊中，下載頁與檔案暫不公開；重新開放時改成 true（並把 src/pages/_download.astro 改回 download.astro）
const DOWNLOAD_OPEN = false;
if (DOWNLOAD_OPEN) {
  cpSync(pub, new URL("download/", dist), { recursive: true });
  console.log("已複製公開詮釋資料到 dist/download/");
}

const pages = new URL("pages/", data);
if (process.env.DEPLOY !== "1" && existsSync(pages)) {
  cpSync(pages, new URL("pages/", dist), { recursive: true, filter: (p) => !/\.(tsv|json|html)$/.test(p) });
  console.log("已複製 data/pages/ 到 dist/pages/（本機預覽用）");
}

const R2_MODE = process.env.DEPLOY === "1" && !!process.env.PAGES_ORIGIN;

// 2c. 公開範圍（src/lib/scope.ts）：SITE_SCOPE=conferences 時只留「歷屆研討會」總覽頁與它用到的檔案，
//     其他頁面、資料檔與搜尋索引都刪掉；舊網址由下方 _redirects 以 302 暫時轉到 /conferences/。
const CONF_ONLY = process.env.SITE_SCOPE === "conferences";
if (CONF_ONLY) {
  const KEEP = new Set(["conferences", "404.html", "_astro", "covers", "fonts", "og", "story",
    "favicon.svg", "favicon-32.png", "apple-touch-icon.png", "robots.txt", "_redirects"]);
  const removed = [];
  for (const name of readdirSync(dist)) {
    if (!KEEP.has(name)) { rmSync(new URL(name, dist), { recursive: true, force: true }); removed.push(name); }
  }
  // 總覽頁只用到地形底圖；各屆分頁（動態路由已不產生）若有殘留也一併清掉
  for (const name of readdirSync(new URL("story/", dist))) if (name !== "terrain-paper.webp") rmSync(new URL(`story/${name}`, dist), { force: true });
  for (const name of readdirSync(new URL("conferences/", dist))) if (name !== "index.html") rmSync(new URL(`conferences/${name}`, dist), { recursive: true, force: true });
  // 沒有搜尋：R2 上的舊搜尋索引在部署第 5 步（--prune）刪除
  rmSync(new URL("pagefind/", data), { recursive: true, force: true });
  // 舊網址（含首頁）暫時轉到歷屆研討會；只轉有頁面的路徑，/_astro/ 等網站檔案不受影響
  const PREFIXES = ["p", "people", "institutions", "places", "species", "taxa", "history", "insights", "search", "about", "download", "network", "bar", "line", "gmap"];
  writeFileSync(new URL("_redirects", dist), [
    "# 暫時只公開歷屆研討會（src/lib/scope.ts）：其他網址 302 轉到總覽頁；重新開放全站時這個檔案會恢復成 public/_redirects",
    "/  /conferences/  302",
    "/index.html  /conferences/  302",
    // 各屆分頁逐年列出（不用 /conferences/*，以免連總覽頁自己也被轉址、無限循環）
    ...Array.from({ length: 2026 - 1986 + 1 }, (_, i) => 1986 + i).flatMap((y) => [`/conferences/${y}  /conferences/  302`, `/conferences/${y}/  /conferences/  302`]),
    ...["network.html", "network2.html", "network2", "story-data.json", "story-titles.json", "search-entities.json"].map((p) => `/${p}  /conferences/  302`),
    ...PREFIXES.flatMap((p) => [`/${p}  /conferences/  302`, `/${p}/*  /conferences/  302`]),
    "",
  ].join("\n"));
  console.log(`公開範圍：只留歷屆研討會總覽頁（刪除 ${removed.length} 項：${removed.join("、")}），舊網址 302 轉到 /conferences/`);
}

if (R2_MODE && !CONF_ONLY) {
  const src = new URL("pagefind/", dist), dest = new URL("pagefind/", data);
  rmSync(dest, { recursive: true, force: true });
  cpSync(src, dest, { recursive: true });
  rmSync(src, { recursive: true, force: true });
  console.log("已把搜尋索引移到 data/pagefind/（上傳 R2 用）");
}

// 3. 安全標頭（Cloudflare Pages 的 _headers）：掃描所有頁面的內嵌 script，計算 SHA-256 雜湊寫進 CSP，
//    不必開放 'unsafe-inline'。原稿頁面圖的來源網域由 PAGES_ORIGIN 指定（例如 https://pages.example.org）。
import { readFileSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const distPath = fileURLToPath(dist);
const hashes = new Set();
const urls = [];
function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) { if (name !== "pages" && name !== "pagefind") walk(p); }
    else if (name.endsWith(".html")) {
      const html = readFileSync(p, "utf-8");
      if (name === "index.html" && !/<meta name="robots" content="noindex/.test(html)) urls.push(p.slice(distPath.length).replace(/index\.html$/, ""));
      for (const m of html.matchAll(/<script(?![^>]*\bsrc=)(?![^>]*application\/ld\+json)[^>]*>([\s\S]*?)<\/script>/g)) {
        if (m[1].trim()) hashes.add(`'sha256-${createHash("sha256").update(m[1]).digest("base64")}'`);
      }
    }
  }
}
walk(distPath);
const pagesOrigin = process.env.PAGES_ORIGIN ? ` ${process.env.PAGES_ORIGIN.replace(/\/$/, "")}` : "";
// 程式與 fetch 只放行 R2 的搜尋索引路徑（/pagefind/），不放行整個網域：
// 就算 R2 寫入金鑰外洩、被上傳惡意腳本到其他路徑，也不能在網站上執行。
const pagefindSrc = R2_MODE && !CONF_ONLY ? `${pagesOrigin}/pagefind/` : "";
// Cloudflare Web Analytics：Cloudflare 在頁面插入 static.cloudflareinsights.com 的 beacon，送資料到 cloudflareinsights.com
const cfAnalytics = { script: " https://static.cloudflareinsights.com", connect: " https://cloudflareinsights.com" };
const csp = [
  "default-src 'self'",
  `script-src 'self' 'wasm-unsafe-eval'${pagefindSrc}${cfAnalytics.script} ${[...hashes].sort().join(" ")}`,
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' data:${pagesOrigin}`,
  // 口述歷史的原音（R2 的 /audio/），一樣只放行那個路徑
  `media-src 'self'${R2_MODE ? `${pagesOrigin}/audio/` : ""}`,
  "font-src 'self'",
  `connect-src 'self'${pagefindSrc}${cfAnalytics.connect}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  "upgrade-insecure-requests",
].join("; ");
// 正式網址是自訂網域時，*.pages.dev（含各次部署的預覽網址）加 noindex，避免與正式網域重複收錄
const SITE_URL = process.env.SITE_URL ?? "https://cabe.tw";
const noindexPagesDev = new URL(SITE_URL).hostname.endsWith(".pages.dev") ? "" : `
https://:project.pages.dev/*
  X-Robots-Tag: noindex

https://:version.:project.pages.dev/*
  X-Robots-Tag: noindex
`;
writeFileSync(join(distPath, "_headers"), `/*
  Content-Security-Policy: ${csp}
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()
  Strict-Transport-Security: max-age=31536000; includeSubDomains
  Cross-Origin-Opener-Policy: same-origin

/_astro/*
  Cache-Control: public, max-age=31536000, immutable

/covers/*
  Cache-Control: public, max-age=604800, stale-while-revalidate=2592000

/og/*
  Cache-Control: public, max-age=86400, stale-while-revalidate=604800

/fonts/files/*
  Cache-Control: public, max-age=31536000, immutable

/fonts/fonts.css
  Cache-Control: public, max-age=86400, stale-while-revalidate=604800

/story/*
  Cache-Control: public, max-age=86400, stale-while-revalidate=604800

# 首頁一律以 ?v=內容雜湊 請求這兩個檔案（lib/story/story-json.ts），內容改變時網址跟著變，所以可以長期快取
/story-data.json
  Cache-Control: public, max-age=31536000, immutable

/story-titles.json
  Cache-Control: public, max-age=31536000, immutable

/search-entities.json
  Cache-Control: public, max-age=3600, stale-while-revalidate=86400

# 關係圖頁一律以 ?v=內容雜湊 請求這個檔案（lib/network-data.ts），內容改變時網址跟著變，所以可以長期快取
/people/network.json
  Cache-Control: public, max-age=31536000, immutable

/places/data.json
  Cache-Control: public, max-age=3600, stale-while-revalidate=86400

${noindexPagesDev}`);
console.log(`已產生 _headers（內嵌 script 雜湊 ${hashes.size} 個）`);

// 4. 網站地圖（sitemap.xml）與 robots.txt 的 Sitemap 宣告；網址依 SITE_URL／SITE_BASE（與 astro.config.mjs 相同）
const site = SITE_URL.replace(/\/$/, "");
const base = (process.env.SITE_BASE ?? "/").replace(/\/$/, "");
const loc = (u) => `${site}${base}/${u}`.replace(/&/g, "&amp;");
writeFileSync(join(distPath, "sitemap.xml"), `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls.sort().map((u) => `<url><loc>${loc(u)}</loc></url>`).join("\n")}
</urlset>
`);
const robots = join(distPath, "robots.txt");
writeFileSync(robots, readFileSync(robots, "utf-8").trimEnd() + `\n\nSitemap: ${site}${base}/sitemap.xml\n`);
console.log(`已產生 sitemap.xml（${urls.length} 頁）`);
