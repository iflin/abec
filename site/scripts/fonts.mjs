// 建置前：把需要的字型（@fontsource）整理成 public/fonts/fonts.css 與 woff2 檔。
// 只取 woff2（現代瀏覽器都支援），字型 CSS 由頁面非同步載入，不阻擋首屏（見 layouts/Base.astro）。
import { copyFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "public", "fonts");
const FACES = [
  ["noto-sans-tc", "400"], ["noto-sans-tc", "700"], ["noto-sans-tc", "900"],
  ["noto-serif-tc", "400"], ["noto-serif-tc", "700"], ["ibm-plex-mono", "400"],
];

// 優先依網站用字重新分片（scripts/fonts.py，需要 Python 的 fontTools 與 brotli）；不能執行時退回直接複製 @fontsource 的切片
import { spawnSync } from "node:child_process";
const py = spawnSync("python3", [join(root, "scripts", "fonts.py"), out], { stdio: "inherit" });
if (py.status === 0) process.exit(0);
console.warn("字型重新分片失敗，改用 @fontsource 原本的切片");

rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, "files"), { recursive: true });
let css = "/* 由 scripts/fonts.mjs 產生，請勿手動編輯 */\n";
let files = 0;
for (const [pkg, w] of FACES) {
  const dir = join(root, "node_modules", "@fontsource", pkg);
  const src = readFileSync(join(dir, `${w}.css`), "utf-8")
    // 去掉 woff 備援，只留 woff2
    .replace(/,\s*url\(\.\/files\/[^)]+\.woff\)\s*format\(["']woff["']\)/g, "");
  for (const m of src.matchAll(/url\(\.\/files\/([^)]+\.woff2)\)/g)) {
    copyFileSync(join(dir, "files", m[1]), join(out, "files", m[1]));
    files++;
  }
  // 內文字型用 optional：首次造訪若 100ms 內沒載到，就沿用系統中文字型（不再中途替換、避免重排）；
  // 標題字型（宋體、粗黑）維持 swap，載入後替換以保留設計。
  const display = pkg === "noto-sans-tc" && w === "400" ? "optional" : "swap";
  css += src.replace(/url\(\.\/files\//g, "url(files/").replace(/font-display:\s*swap/g, `font-display: ${display}`);
}
writeFileSync(join(out, "fonts.css"), css);
console.log(`字型：${FACES.length} 組、${files} 個 woff2 → public/fonts/`);
