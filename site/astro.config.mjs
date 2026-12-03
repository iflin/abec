import { defineConfig } from "astro/config";

// 正式網址與路徑前綴。部署在 Cloudflare Pages（網域根目錄）。
// 正式網域為 cabe.tw；要改網址時，建置前設定環境變數 SITE_URL，並同步修改 pipeline/config.toml 的 [site] url。
const SITE_URL = process.env.SITE_URL ?? "https://cabe.tw";
const BASE = process.env.SITE_BASE ?? "/";
// 搜尋索引（Pagefind）的位置：正式部署且設了 PAGES_ORIGIN 時放在 R2（scripts/postbuild.mjs 移出網站、
// pipeline/tools/upload_pages.py 上傳），以節省 Cloudflare Pages 的檔案數；否則放在網站內 /pagefind/。
const R2_MODE = process.env.DEPLOY === "1" && !!process.env.PAGES_ORIGIN;
const PAGEFIND_BASE = R2_MODE ? `${process.env.PAGES_ORIGIN.replace(/\/$/, "")}/pagefind/` : `${BASE.replace(/\/$/, "")}/pagefind/`;

export default defineConfig({
  site: SITE_URL,
  base: BASE,
  trailingSlash: "always",
  build: { format: "directory" },
  // 不把小檔（尤其中文字型的子集）內嵌成 base64：內嵌會讓共用 CSS 膨脹到三百多 KB 並阻擋首屏繪製
  vite: {
    build: { assetsInlineLimit: 0 },
    define: { __PAGEFIND_BASE__: JSON.stringify(PAGEFIND_BASE), __PAGEFIND_REMOTE__: JSON.stringify(R2_MODE) },
  },
});
