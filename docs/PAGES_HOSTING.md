# 原稿頁面圖託管（Cloudflare R2）

每篇發表的原稿頁面圖（`data/presentations.json` 的 `page_images`）放在物件儲存，網站以網址讀取。
圖檔約 2,400 頁、90 MB，不進 git。

## 一次性設定

1. **建立 bucket**：Cloudflare 後台 → R2 → Create bucket（例如 `abec-pages`）。
2. **開放公開讀取**（擇一）：
   - 自訂網域（建議）：bucket → Settings → Custom Domains，例如 `pages.cabe.tw`。
   - 或開啟 `r2.dev` 子網域（官方建議僅供測試）。
3. **建立 API 金鑰**：R2 → Manage R2 API Tokens → Create API token，
   權限 Object Read & Write，限定這個 bucket。記下 Access Key ID、Secret Access Key 與 Account ID。
4. **本機設定**（不進 git）：
   - `pipeline/config.local.toml`：
     ```toml
     [pages]
     base_url = "https://pages.cabe.tw"
     bucket = "abec-pages"
     endpoint = "https://<ACCOUNT_ID>.r2.cloudflarestorage.com"
     ```
   - `pipeline/.env`：
     ```
     R2_ACCESS_KEY_ID=...
     R2_SECRET_ACCESS_KEY=...
     ```
5. `pip3 install boto3`

## 上傳與更新

```bash
python3 pipeline/tools/render_pages.py          # 轉圖（只轉新的）
python3 pipeline/tools/upload_pages.py          # 預演：列出要上傳的檔案
python3 pipeline/tools/upload_pages.py --yes    # 實際上傳（只傳新增或有變動者）
python3 pipeline/build.py                       # 設了 base_url 後，page_images 變成完整網址
```

- 物件路徑與 `data/` 底下相同：`pages/<年>/<檔案代號>-p<頁>.avif`。
- 只上傳有塗白紀錄（`data/pages/redactions.tsv`）的檔案；已上傳者記在 `data/pages/uploaded.json`（以 MD5 判斷是否變動）。
- `Content-Type: image/avif`，`Cache-Control` 依 `[pages] cache_control`（預設 1 天）。
- 不會刪除遠端物件；本機刪掉的頁面，預演時會列出。
- `--check-remote` 會逐一以 HEAD 確認遠端物件，補傳遺失者。

## 網站端

- `page_images` 為完整網址（設了 `base_url`）或相對於 `data/` 的路徑（未設，本機預覽）。
- 以 `<img>` 直接顯示即可，不需要 CORS 設定；若要用 canvas 或 fetch 讀取，需在 R2 設定 CORS 允許網站網域。
- 圖為灰階 AVIF（150 dpi），各主流瀏覽器都支援。

## 個資

轉圖前已把 email、電話、通訊作者／地址行塗白（`pipeline/abec/pages.py`）。
重新轉圖或新增年份後，上傳前請抽查 `redactions.tsv` 中塗白數為 0、但原稿可能有聯絡資訊的頁面。
