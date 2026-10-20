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
