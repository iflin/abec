# 部署與資料保護（2026-10-20）

## 架構

| 部分 | 放在哪裡 | 公開程度 |
|---|---|---|
| 程式碼（本 repo） | GitHub `iflin/abec`（公開） | 公開 |
| 資料與人工修正紀錄 | `../abec-data`（私有 git repo；`abec/data`、`abec/corrections` 是指向它的符號連結） | **不公開**（含摘要） |
| 網站 | Cloudflare Pages（從本機建置後上傳） | 公開 |
| 原稿頁面圖 | Cloudflare R2（自訂網域） | 公開，但只透過各篇頁面呈現 |
| 單篇分享圖、搜尋索引 | Cloudflare R2（同上） | 公開；放 R2 是為了不超過 Pages 的 2 萬個檔案上限 |
| 公開下載檔 | 網站 `/download/`（CC BY 4.0，不含摘要） | 公開 |

資料不放在公開 repo，所以無法用 `git clone` 一次取得含摘要的完整資料。網站必須由有 `abec-data` 的電腦建置後上傳，不使用 GitHub Actions。

## 一次性設定

### 1. 資料備份（建議）
在 GitHub 建立**私有** repo（例如 `iflin/abec-data`），把 `../abec-data` 推上去當作備份：
```bash
cd ../abec-data
git remote add origin git@github.com:iflin/abec-data.git
git push -u origin main
```

### 2. Cloudflare Pages
1. Pages 專案 `cabe` 已於 2026-12-03 建立，網址是 `cabe-4ih.pages.dev`（`cabe.pages.dev` 已被他人使用，Cloudflare 自動加尾碼）。
   重建時在 `site/` 執行 `npx wrangler pages project create cabe --production-branch=main --force`：新版 wrangler 預設把 Pages 指令轉給 Workers，`--force` 只在建立專案時需要，之後的 `wrangler pages deploy` 不用加。不要用後台 Create application 的「Upload your static files」，它會要求立刻上傳網站，跳過 R2 的步驟。名稱不同時要改 `site/package.json` 的 `--project-name` 與下面部署指令。
2. 本機登入：`npx wrangler login`（在 `site/` 目錄）。
3. 若使用自訂網域，在 Pages 專案 → Custom domains 加入，並修改：
   - `pipeline/config.toml` 的 `[site] url`
   - 建置時的環境變數 `SITE_URL`（或 `site/astro.config.mjs` 的預設值）

### 3. 抓取門檻（Cloudflare 免費方案即可）
網站需要在 Cloudflare 管理的網域上（自訂網域）才能設定以下規則；`*.pages.dev` 只能用預設保護。
- **Security → Bots**：開啟 Bot Fight Mode。
- **AI Crawl Control**（或 Security → Bots → Block AI bots）：封鎖 AI 訓練爬蟲。`robots.txt` 已宣告不同意，這裡是強制執行。
- **Security → WAF → Rate limiting rules**（免費方案 1 條）：例如同一 IP 對 `/p/*` 或 `/pagefind/*` 每 10 秒超過 60 次請求就封鎖 10 秒。
- R2 自訂網域同樣套用上面的規則，並可加 WAF 規則只允許 `Referer` 為網站網域的請求（防盜連）。
  **`/og/` 路徑要排除在這條規則外**：Facebook、LINE 等社群平台抓分享圖時不帶 Referer。

### 3b. R2 的 CORS 設定（搜尋索引需要）

網站從 R2 載入搜尋索引（`pagefind/`），屬於跨網域讀取，R2 bucket 要設定 CORS（Cloudflare 後台 → R2 → bucket → Settings → CORS Policy）：

```json
[
  {
    "AllowedOrigins": ["https://cabe.tw"],
    "AllowedMethods": ["GET", "HEAD"],
    "AllowedHeaders": ["*"],
    "MaxAgeSeconds": 86400
  }
]
```

- 只允許網站網域，不要用 `*`。
- 防盜連的 WAF 規則不影響搜尋：索引是由網站頁面發出的請求，帶有網站的 `Referer`。
- 安全標頭（`_headers`）的 `script-src`、`connect-src` 會在設了 `PAGES_ORIGIN` 時自動加入 R2 網域。
- 搜尋在 R2 模式下不使用 Web Worker（瀏覽器不允許跨網域 Worker），改在主執行緒搜尋，速度差異不大。

### 4. 原稿頁面圖（R2）
見 [PAGES_HOSTING.md](PAGES_HOSTING.md)。上傳前抽查遮蔽紀錄 `data/pages/redactions.tsv`。
沒有文字層的掃描頁（塗白數 `-1`，自動遮蔽找不到聯絡資訊）不會公開，要人工看過、確認沒有 email／電話／地址後，
把路徑一行一個寫進 `data/pages/reviewed.tsv`，重跑 `build.py` 與上傳才會出現在網站上。
`python3 pipeline/tools/review_sheet.py` 會產生本機檢查頁 `data/pages/review.html`（逐頁勾選後可下載 reviewed.tsv；不上傳）。

每張原稿圖另有寬 240 的縮圖（`<檔名>.thumb.avif`，約 7 KB），單篇頁的「原稿」小卡用它，不必下載整頁。
`render_pages.py`、`ocr_abstracts.py` 轉圖時會一起產生；舊圖用 `python3 pipeline/tools/make_thumbs.py` 補。
縮圖能不能公開跟著原圖。

### 5. 從舊網址搬家（保留搜尋排名）

舊站 `https://iflin.github.io/abec/`（`master` 分支）只有三頁：首頁、`network.html`、`network2.html`，另有 `bar/`、`line/`、`network/`、`gmap/` 等資料檔。目標是每個舊網址都以 301 轉到新站對應頁面，Google 會把排名移到新網域。
**新站確認正常之後**才做下面的步驟。

1. **網域統一**：Cloudflare Pages 專案 → Custom domains 加入 `cabe.tw`（主網域，不加 www）；`www.cabe.tw` 用 Cloudflare 的 Redirect Rules 301 轉到 `https://cabe.tw`，並保留路徑。
   建置時設 `SITE_URL=https://cabe.tw`，並修改 `pipeline/config.toml` 的 `[site] url`，canonical、`sitemap.xml`、分享圖網址才會指向正式網域。
   `SITE_URL` 不是 `*.pages.dev` 時，`postbuild.mjs` 會在 `_headers` 為 `*.pages.dev` 加 `X-Robots-Tag: noindex`，避免與正式網域重複收錄。
   要讓 `cabe-4ih.pages.dev` 直接轉到正式網域，可另外設 Cloudflare 的 Bulk Redirects（帳號層級，`*.pages.dev` 不在自己的網域上，不能用 Redirect Rules）。
2. **舊網址轉址（GitHub 端）**：`iflin/abec` → Settings → Pages → Custom domain 填入正式網域並儲存（DNS 仍指向 Cloudflare，不必改）。
   GitHub 會把 `iflin.github.io/abec/<路徑>` 301 轉到 `https://cabe.tw/<路徑>`；DNS 檢查會顯示失敗，不影響轉址。
   建議同時在 GitHub 帳號 Settings → Pages → Verified domains 驗證這個網域，避免被別人的 repo 佔用。設定後確認：
   ```bash
   curl -sI https://iflin.github.io/abec/ | head -3            # 應為 301，location 指向正式網域
   curl -sI https://iflin.github.io/abec/network.html | head -3
   ```
   **如果不是 301**：改在 `master` 分支把三個 HTML 頁換成轉址頁（`<link rel="canonical">`、`<meta http-equiv="refresh" content="0; url=…">` 與 `location.replace`），Google 會視同永久轉址。
   不論哪一種，GitHub Pages 與 `master` 分支都要**永久保留**，不要停用或刪除。
3. **舊路徑對照（新站端）**：`site/public/_redirects` 把舊路徑轉到新頁面（`network*.html` → `/people/network/`，資料檔 → `/download/`，`gmap/` → `/places/`）。
   GitHub 轉址後的網址會落在新網域的同一路徑，再由這裡轉到對應頁面。
4. **Search Console**：新網域用 DNS TXT 驗證為「網域資源」，提交 `https://cabe.tw/sitemap.xml`。
   舊站是子路徑（`/abec/`），不能用「網址變更」工具，只靠 301；可在舊站資源用「網址檢查」確認 Google 看到轉址。Bing Webmaster Tools 可直接從 Search Console 匯入。
5. **外部連結**：Facebook 粉專（abecHistory）、repo 的 README 與 About 欄、學會或系所網頁上的連結改成新網址。

搬家後幾週內排名可能短暫波動，屬正常現象。

## 每次更新的步驟

```bash
python3 pipeline/build.py                      # 1. 產生資料（含個資檢查，有 email／電話會中止）
cd ../abec-data && git add -A && git commit -m "更新資料" && cd ../abec   # 2. 資料存檔
cd site && npm run deploy                     # 3. 正式建置 → 檢查檔案數 → 上傳 R2 → 上傳網站 → 清理 R2 舊檔
```
`npm run deploy`（`site/scripts/deploy.mjs`）依序做完下面五步，任何一步失敗就停下來、不會跳到下一步：
1. 正式建置（`DEPLOY=1`，`PAGES_ORIGIN` 預設 `https://pages.cabe.tw`、`SITE_URL` 預設 `https://cabe.tw`，可用環境變數覆寫）。
2. 檢查網站檔案數（超過 19,500 個就中止）與搜尋索引已移出網站。
3. `python3 pipeline/tools/upload_pages.py --yes`：原稿頁面圖、分享圖、搜尋索引上傳 R2（一定要在上傳網站之前）。
4. `npx wrangler pages deploy dist --project-name=cabe --branch=main`：上傳網站。
5. `python3 pipeline/tools/upload_pages.py --yes --prune`：刪除 R2 上的舊搜尋索引與已不能公開的頁。

> 2026-12-04 之前 `npm run deploy` 只做建置與上傳網站，沒設 `PAGES_ORIGIN` 時檔案數會超過上限而失敗；現在已改成上面的完整流程。
- `npm run build`：本機預覽用，會把 `data/pages/` 複製進網站。
- `npm run build:deploy`：只做正式建置與檢查（上面的 1–2 步），不上傳任何東西，用來部署前預演。正式建置不複製原稿圖（改由 R2 提供）；單篇分享圖（約 5,400 張）也改輸出到 `data/og/p/`、由 `upload_pages.py` 上傳 R2，避免網站檔案數超過 Cloudflare Pages 的 2 萬個上限。搜尋索引（Pagefind，約 7,200 個檔）同樣移到 `data/pagefind/` 上傳 R2。目前網站本身約 10,700 個檔案。上傳順序不能顛倒：如果先上傳網站、後上傳索引，中間這段時間搜尋會找不到新的索引。
- 分享圖：`site/scripts/og.mjs`（Satori）在建置時產生，以內容雜湊快取在 `site/node_modules/.cache/og/`；第一次約 15 分鐘，之後只重畫有變動的。罕用字（如「鰏」）以 macOS 內建字型子集補字（`pipeline/tools/og_fallback_font.py`，需要 fontTools），字型檔不進 repo、不部署。
- 地形光影與主視覺用 Blender 5.2 背景模式算繪：`pipeline/tools/build_terrain.py`（烘焙）、`pipeline/tools/render_keyvisual.py`（主視覺）。找不到 Blender 時，地形退回一般山影計算。
- `npm run preview:headers`：用 wrangler 在本機模擬 Cloudflare Pages，含 `_headers` 安全標頭（重新建置後要重啟，否則仍使用舊的標頭）。

## 安全設定一覽

- **安全標頭**：`site/scripts/postbuild.mjs` 產生 `dist/_headers`，含 CSP（內嵌 script 以 SHA-256 雜湊放行，不開 `unsafe-inline`）、X-Frame-Options、HSTS、Referrer-Policy、Permissions-Policy。
- **個資**：`pipeline/abec/privacy.py` 在寫出資料前移除 email、電話、門牌地址，並再檢查一次。
- **第三方服務**：字型自架（不連 Google Fonts）、沒有分析或追蹤程式、舊站（含 Facebook SDK、plotdb、Google 試算表）不再部署，程式碼保留在 `legacy-2018` 標籤。
- **聯絡信箱**：HTML 中不出現完整 email，點擊時才組出。
- **套件**：Astro 7；Node 版本由 `mise.toml` 固定。`npm audit` 剩 satori 底下 fflate 的 moderate 警告（建置時產生分享圖用，不進網站；修正版是 satori 大改版，暫不升級）。
- **CSP 與 R2**：`script-src`、`connect-src` 只放行 R2 的 `/pagefind/` 路徑，圖片才放行整個 R2 網域。
- **字型**：內文用系統字，只自架宋體（標題）與等寬字；字型檔名含內容雜湊，長期快取。

## 讀者錯誤回報

單篇頁的「回報錯誤」表單（`site/src/components/ReportForm.astro`）送到 Pages Function `site/functions/api/report.js`，
存進 D1 資料庫 `cabe-reports`（綁定寫在 `site/wrangler.toml`；有了這個檔，Pages 專案的綁定以它為準）。
不存 IP、User-Agent 或聯絡方式。資料表結構在 `site/migrations/`，新增 migration 後執行
`npx wrangler d1 migrations apply cabe-reports --remote`（在 site/）。

    python3 pipeline/tools/reports.py              # 列出未處理的回報
    python3 pipeline/tools/reports.py done 3 5     # 標為已更正（wontfix：不更正）

**每日通知信**：Worker `workers/report-digest`（cabe-report-digest）每天台灣時間 09:00 檢查還沒通知過的新回報，
有才寄一封摘要信（Cloudflare Email Routing，寄件者 notify@cabe.tw），沒有就不寄；寄出後記下 `notified` 時間，不會重複通知。
收件信箱存在 Worker 的加密變數 `NOTIFY_TO`（不進 repo），必須是 Email Routing 已驗證的收件地址。
修改程式後在 workers/report-digest 執行 `../../site/node_modules/.bin/wrangler deploy`；換收件信箱執行 `wrangler secret put NOTIFY_TO`。
本機測試：`wrangler dev --test-scheduled`，再開 `http://localhost:8787/__scheduled`（信件寫成 .eml 檔，不會真的寄出；本機收件信箱寫在 `.dev.vars`）。
cabe.tw 的 DNS 需要 Email Routing 的 MX、SPF（`v=spf1 include:_spf.mx.cloudflare.net ~all`）與 DKIM 紀錄。

本機測試：`npm run preview:headers`（wrangler pages dev，使用本機 D1；先 `npx wrangler d1 migrations apply cabe-reports --local`），
再用 `reports.py --local` 查看。

## 注意

- **只 push `redesign-2026` 分支。** 以下本機參照仍含有摘要資料，**不要 push**：
  - 分支 `p4-source-reparse`
  - 標籤 `backup/redesign-2026-before-strip`
  - `refs/original/…`（`git filter-branch` 的備份）

  確認不再需要後可刪除：`git branch -D p4-source-reparse`、`git tag -d backup/redesign-2026-before-strip`、`git update-ref -d refs/original/refs/heads/redesign-2026`。
- 舊站的 Google Maps 金鑰仍在 git 歷史裡（`master`、`legacy-2018`），已在 Google Cloud 刪除，不再有效。
- 新站上線後，舊網址（`iflin.github.io/abec`）依上面「從舊網址搬家」轉到新網址。
