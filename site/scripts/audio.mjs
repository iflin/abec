// 口述歷史的原音音軌（pipeline/tools/build_oral_audio.py 產生在 ../data/audio/）。
// 本機預覽：複製到 public/audio/（不進 git），由網站直接提供。
// 正式部署（DEPLOY=1＋PAGES_ORIGIN）：音檔由 upload_pages.py 上傳 R2，網站裡不放（Cloudflare Pages 單檔上限 25 MB），
// 這裡把 public/audio/ 清掉，避免舊檔被一起部署。
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "public", "audio");
const R2_MODE = process.env.DEPLOY === "1" && !!process.env.PAGES_ORIGIN;

rmSync(out, { recursive: true, force: true });
if (!R2_MODE) {
  const dataDir = join(root, "src", "data");
  for (const f of readdirSync(dataDir).filter((f) => /^oral-.+-audio\.json$/.test(f))) {
    const { file } = JSON.parse(readFileSync(join(dataDir, f), "utf-8"));
    const src = join(root, "..", "data", file);
    if (!existsSync(src)) { console.warn(`找不到原音檔 ${src}：頁面上的播放器會無法播放`); continue; }
    mkdirSync(out, { recursive: true });
    copyFileSync(src, join(root, "public", file));
  }
}
