// 本機預覽用：data/pages/（原稿頁面圖，不進 git）存在時複製到 dist/pages/。
// 正式部署改由 Cloudflare R2 提供（pipeline 設定 [pages] base_url 後，page_images 為完整網址）。
import { cpSync, existsSync } from "node:fs";
const src = new URL("../../data/pages/", import.meta.url);
if (existsSync(src)) {
  cpSync(src, new URL("../dist/pages/", import.meta.url), {
    recursive: true,
    filter: (p) => !/\.(tsv|json)$/.test(p),
  });
  console.log("已複製 data/pages/ 到 dist/pages/（本機預覽用）");
}
