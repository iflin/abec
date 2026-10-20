// 社群分享圖（og:image）的路徑。圖由 scripts/og.mjs 在建置後產生到 dist/og/，規則要與那邊一致。
// 單篇分享圖有五千多張：正式部署時與原稿頁面圖一起放在 R2（PAGES_ORIGIN），
// 避免 Cloudflare Pages 的 2 萬檔案上限；本機預覽時放在網站裡。
const R2 = process.env.DEPLOY === "1" && process.env.PAGES_ORIGIN ? process.env.PAGES_ORIGIN.replace(/\/$/, "") : "";
export const ogPaper = (id: string) => (R2 ? `${R2}/og/p/${id}.jpg` : `og/p/${id}.jpg`);
export const ogConference = (year: number) => `og/conferences/${year}.jpg`;
export const ogTaxon = (key: string) => `og/taxa/${key}.jpg`;
export const OG_DEFAULT = "og/default.jpg";
