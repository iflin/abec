import { defineConfig } from "astro/config";

// 正式網址與路徑前綴。部署在 Cloudflare Pages（網域根目錄）。
// 改用自訂網域時，建置前設定環境變數 SITE_URL，並同步修改 pipeline/config.toml 的 [site] url。
const SITE_URL = process.env.SITE_URL ?? "https://abec.pages.dev";
const BASE = process.env.SITE_BASE ?? "/";

export default defineConfig({
  site: SITE_URL,
  base: BASE,
  trailingSlash: "always",
  build: { format: "directory" },
  // 不把小檔（尤其中文字型的子集）內嵌成 base64：內嵌會讓共用 CSS 膨脹到三百多 KB 並阻擋首屏繪製
  vite: { build: { assetsInlineLimit: 0 } },
});
