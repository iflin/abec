// 正式部署（npm run deploy）：依 docs/DEPLOY.md 的順序一次做完。
//   1. 正式建置（DEPLOY=1＋PAGES_ORIGIN）：搜尋索引移到 data/pagefind/、單篇分享圖輸出到 data/og/p/
//   2. 檢查網站檔案數低於 Cloudflare Pages 的 2 萬個上限
//   3. 原稿頁面圖、分享圖、搜尋索引上傳 R2（一定要在上傳網站之前，否則新網站會找不到新的索引）
//   4. 上傳網站到 Cloudflare Pages
//   5. 刪除 R2 上的舊搜尋索引與已不能公開的頁
// 加 --dry-run 只做 1–2（建置與檢查），不上傳任何東西。
// 資料更新（pipeline/build.py 與 abec-data 存檔）不在這裡，見 docs/DEPLOY.md。
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const site = fileURLToPath(new URL("..", import.meta.url));
const repo = fileURLToPath(new URL("../..", import.meta.url));
const dryRun = process.argv.includes("--dry-run");
const LIMIT = 20000;
const MARGIN = 500; // 留一點餘裕，接近上限就先停下來

const env = {
  ...process.env,
  DEPLOY: "1",
  PAGES_ORIGIN: process.env.PAGES_ORIGIN || "https://pages.cabe.tw",
  SITE_URL: process.env.SITE_URL || "https://cabe.tw",
  // 公開範圍（src/lib/scope.ts）：內容補齊前只公開歷屆研討會總覽；重新開放全站時改為 "full"
  SITE_SCOPE: process.env.SITE_SCOPE || "conferences",
};

function run(step, cmd, args, cwd) {
  console.log(`\n── ${step}：${cmd} ${args.join(" ")}`);
  const r = spawnSync(cmd, args, { cwd, env, stdio: "inherit" });
  if (r.status !== 0) {
    console.error(`\n✘ ${step}失敗（結束碼 ${r.status ?? r.signal}），部署中止。`);
    process.exit(r.status || 1);
  }
}

function countFiles(dir) {
  let n = 0;
  for (const e of readdirSync(dir, { withFileTypes: true })) n += e.isDirectory() ? countFiles(`${dir}/${e.name}`) : 1;
  return n;
}

console.log(`部署設定：SITE_URL=${env.SITE_URL}、PAGES_ORIGIN=${env.PAGES_ORIGIN}、SITE_SCOPE=${env.SITE_SCOPE}${dryRun ? "（預演，不上傳）" : ""}`);
run("1. 正式建置", "npm", ["run", "build"], site);

const files = countFiles(`${site}dist`);
console.log(`\n── 2. 檢查：網站共 ${files.toLocaleString()} 個檔案（上限 ${LIMIT.toLocaleString()}）`);
if (existsSync(`${site}dist/pagefind`)) { // 只公開歷屆研討會時也一併刪除（scripts/postbuild.mjs）
  console.error("✘ dist/pagefind/ 還在：搜尋索引沒有移去 R2，請檢查 scripts/postbuild.mjs。部署中止。");
  process.exit(1);
}
if (files > LIMIT - MARGIN) {
  console.error(`✘ 檔案數太接近或超過 Cloudflare Pages 的上限，部署中止。`);
  process.exit(1);
}

if (dryRun) {
  console.log("\n預演完成：建置與檢查都通過，沒有上傳任何東西。");
  process.exit(0);
}

run("3. 上傳 R2", "python3", ["pipeline/tools/upload_pages.py", "--yes"], repo);
run("4. 上傳網站", "npx", ["wrangler", "pages", "deploy", "dist", "--project-name=cabe", "--branch=main"], site);
run("5. 清理 R2 舊檔", "python3", ["pipeline/tools/upload_pages.py", "--yes", "--prune"], repo);
console.log("\n✔ 部署完成：https://cabe.tw");
