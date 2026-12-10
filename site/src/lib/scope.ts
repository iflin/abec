// 網站公開範圍（2026-12-10）：內容還在補齊，正式網站暫時只公開「歷屆研討會」總覽頁（/conferences/）。
// 建置時由環境變數 SITE_SCOPE 決定：scripts/deploy.mjs 預設設為 "conferences"；本機開發與一般建置不設，維持完整網站。
// 在 conferences 範圍下：
//   - 其他頁面不產生（動態路由回傳空清單，其餘頁面由 scripts/postbuild.mjs 刪除），舊網址以 302 暫時轉到 /conferences/
//   - 導覽樹、羅盤、搜尋、頁尾網站地圖、麵包屑都不顯示，改為只有站名與亮暗切換的簡單頁首
//   - 總覽頁上連到各屆分頁、口述歷史的連結改為純文字
// 重新開放全站：把 scripts/deploy.mjs 的 SITE_SCOPE 預設改為 "full"（或部署時設 SITE_SCOPE=full）。
export const CONF_ONLY = process.env.SITE_SCOPE === "conferences";
