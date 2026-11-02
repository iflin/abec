# 資料欄位說明

資料本身放在私有的 `abec-data` repo（`abec/data` 為指向 `../abec-data/data` 的符號連結）。公開下載的詮釋資料見網站「資料下載」。

## presentations.json 欄位（P4 新增）

| 欄位 | 說明 |
|---|---|
| `source_level` | `original`：以數位原生原始檔（摘要集 PDF／Word、議程）重新轉出；`manual+ocr_abstract`：題目、作者、單位、形式沿用主總表，摘要與關鍵字取自 OCR 文字（目前只有 1995）；`manual`：沿用主總表等人工整理資料 |
| `abstract_level` | 摘要來源：`digital`（數位原生文字層）、`ocr`（OCR 文字）、`none`（無摘要） |
| `abstract_proofread` | OCR 文字已逐篇對照原稿校對（早年摘要；2020 文字層損毀的 38 頁見 `data/extra/ocr2020/proof.json`） |
| `source_original` | 原始檔位置 `{file, page}`；page 為 PDF 頁碼，Word 為段落序號（`¶123`） |
| `abstract`、`abstract_en` | 摘要（段落以換行分隔）；只有一種語言時放在 `abstract` |
| `keywords`、`keywords_en` | 關鍵字 |
| `affiliations` | 依上標編號排列的單位清單；`affiliation` 為合併字串（相容舊欄位） |
| `authors[].affil` | 作者對應的單位編號（1 起算） |
| `authors[].corresponding` | 原始檔標為通訊作者（`*`）；`presenter` 為報告者 |
| `authors[].name_from_master` | 原始檔的姓名有無法解碼的字（〓），改用主總表寫法（原始解碼值在 `raw_name`） |
| `authors_en` | 原始檔同時列出中英文作者時的英文作者 |
| `raw.master` | 被原始檔取代前的主總表值 |
| `page_images` | 原稿頁面圖（相對於 `data/` 的路徑，如 `pages/2009/1a2b3c4d-p022.avif`）。AVIF、150 dpi、灰階；email、電話、通訊地址已塗白。圖檔由 `pipeline/tools/render_pages.py` 產生，放在 `data/pages/`（約 90 MB，不進 git），託管於 Cloudflare R2；設定 `[pages] base_url` 後為完整網址（見 `docs/PAGES_HOSTING.md`） |
| `merged_ids` | 併入本筆的主總表重複紀錄 |
| `ocr_suspects` | OCR 摘要中的疑似錯字（只標記不修改；明細見 `review/ocr_suspects.csv`）。OCR 摘要已做簡轉繁（只轉 Big5 以外的字）與日文舊字形統一 |
| `raw.source` | 原始檔轉出的題目與作者（正規化前） |

原始檔與主總表不一致處見 `review/source_vs_master.csv`（欄位：id、year、field、source_value、master_value、similarity、source、master_source、match、decision、category、needs_review、review；decision 為規則採用的一邊，category 為差異分類，needs_review 標出需要看原稿確認者，review 為看原稿後的判定，判定本身寫在 `corrections/source_review.tsv`）。field 為 `record` 表示整筆只在其中一邊。email、電話、地址不輸出。

摘要只在網站頁面展示，不放進公開 repo 與公開下載檔。
