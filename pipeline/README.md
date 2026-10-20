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
