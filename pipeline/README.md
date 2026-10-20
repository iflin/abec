# pipeline

資料處理流程（Python）：匯入、正規化、各年 parser、品質檢查。原始資料不在 repo 內，路徑設定於 `config.local.toml`。

## 執行

```bash
pip3 install openpyxl pdfplumber python-docx opencc-python-reimplemented
python3 pipeline/build.py              # 全部重建
python3 pipeline/check_source.py 2009 --diff   # 檢查單一年份的原始檔轉出
python3 pipeline/tools/learn_cidmap.py 2011    # 重新學 2011／2012 PDF 的字形對照表（先 2011 再 2012，再跑一次 2011）
```

`learn_cidmap.py` 的語料取自 `data/presentations.json`（數位原生年份的摘要），所以要在 build 之後執行；
產出的 `pipeline/abec/sources/cidmaps/*.json` 有進 git，build 只讀取它，不會重學。

另需 poppler 的 `pdftotext`。

## 2011、2012 字形判讀（不確定字的人工／看圖確認）

對照表中證據不足的字形（無法解碼、只靠 OCR 投票、無佐證的偏移量、與 OCR 意見相反者），
以原稿圖片確認後寫入 `pipeline/abec/sources/cidmaps/<年>.overrides.json`，解碼時優先採用。

```bash
python3 pipeline/tools/glyph_sheets.py 2012                      # 產出待判讀圖表（pipeline/.glyph_sheets/2012/）
python3 pipeline/tools/apply_glyph_reading.py 2012 判讀.tsv       # 判讀結果（編號<TAB>字）寫入 overrides
python3 pipeline/tools/learn_cidmap.py 2012 && python3 pipeline/build.py
```

圖表上每個目標字以紅框標示；已寫入 overrides 的字形（含確認無誤者）不會再列出，
所以清單為 0 項即代表全部確認完畢。目前 2011、2012 都是 0 項。

## 原稿頁面圖

```bash
python3 pipeline/tools/render_pages.py        # 只轉還沒有的頁面（--force 全部重轉）
python3 pipeline/build.py                     # 附上 page_images
```

上傳到 Cloudflare R2 與網址設定見 `docs/PAGES_HOSTING.md`（`pipeline/tools/upload_pages.py`，預設只預演）。

每篇對應「本篇起始頁到下一篇起始頁前一頁」（最多 3 頁）。轉圖前以文字層定位 email、電話、
通訊作者／地址行並塗白；塗白區域數記在 `data/pages/redactions.tsv`。

## 原始檔與主總表差異的審查

`data/review/source_vs_master.csv` 的 `needs_review` 標出需要看原稿確認的差異。看過後把判定寫進
`corrections/source_review.tsv`（id、field、verdict、note、value）：
verdict 為 source（原始檔對）、master（採主總表）、both（兩邊皆可）、fix（以 value 為準）。
master 與 fix 會在 build 時套用到資料。

## 地形素材（首頁第 2 章）

```bash
python3 -m venv pipeline/.venv
pipeline/.venv/bin/pip install rasterio pyproj numpy pillow scipy
pipeline/.venv/bin/python pipeline/tools/build_terrain.py
```

讀取內政部 20m DEM（2025 版；新竹山區的無資料區以較早的全臺 DEM 補），輸出 `site/public/story/` 的高度網格、地形貼圖與舉辦地點座標。DEM 路徑寫在 `pipeline/tools/build_terrain.py`。
