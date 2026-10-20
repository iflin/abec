// 建置後處理：
// 1. 公開詮釋資料（data/public/）→ dist/download/
// 2. 本機預覽用的原稿頁面圖（data/pages/）→ dist/pages/。
//    正式部署由 Cloudflare R2 提供，所以 DEPLOY=1 時不複製（也避免超過 Pages 的檔案數上限）。
import { cpSync, existsSync } from "node:fs";

const data = new URL("../../data/", import.meta.url);
const dist = new URL("../dist/", import.meta.url);

const pub = new URL("public/", data);
if (!existsSync(pub)) {
  console.error("找不到 data/public/（公開下載檔），請先執行 python3 pipeline/build.py");
  process.exit(1);
}
cpSync(pub, new URL("download/", dist), { recursive: true });
console.log("已複製公開詮釋資料到 dist/download/");

const pages = new URL("pages/", data);
if (process.env.DEPLOY !== "1" && existsSync(pages)) {
  cpSync(pages, new URL("pages/", dist), { recursive: true, filter: (p) => !/\.(tsv|json)$/.test(p) });
  console.log("已複製 data/pages/ 到 dist/pages/（本機預覽用）");
}

// 3. 安全標頭（Cloudflare Pages 的 _headers）：掃描所有頁面的內嵌 script，計算 SHA-256 雜湊寫進 CSP，
//    不必開放 'unsafe-inline'。原稿頁面圖的來源網域由 PAGES_ORIGIN 指定（例如 https://pages.example.org）。
import { readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const distPath = fileURLToPath(dist);
const hashes = new Set();
function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) { if (name !== "pages" && name !== "pagefind") walk(p); }
    else if (name.endsWith(".html")) {
      const html = readFileSync(p, "utf-8");
      for (const m of html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)) {
        if (m[1].trim()) hashes.add(`'sha256-${createHash("sha256").update(m[1]).digest("base64")}'`);
      }
    }
  }
}
walk(distPath);
const pagesOrigin = process.env.PAGES_ORIGIN ? ` ${process.env.PAGES_ORIGIN}` : "";
const csp = [
  "default-src 'self'",
  `script-src 'self' 'wasm-unsafe-eval' ${[...hashes].sort().join(" ")}`,
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' data:${pagesOrigin}`,
  "font-src 'self' data:", // Vite 會把小型字型子集內嵌成 data: URI
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  "upgrade-insecure-requests",
].join("; ");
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

/download/*
  Cache-Control: public, max-age=3600
`);
console.log(`已產生 _headers（內嵌 script 雜湊 ${hashes.size} 個）`);
