# site

Astro 網站：資料庫頁面（搜尋、單篇、歷屆）與首頁。資料來自 repo 根目錄的 `data/`（由 `pipeline/build.py` 產生）。

```bash
npm install
npm run build     # 建置網站並產生 Pagefind 搜尋索引（dist/）
npm run preview   # 在 http://localhost:4321/abec/ 預覽
```

- 搜尋使用 Pagefind。因為 Pagefind 對中文的斷詞在索引和查詢時不一致，每篇另外寫入編碼過的中文雙字索引（`src/lib/data.ts` 的 `cjkGrams`），查詢時也用相同規則轉換（`src/lib/pagefind.ts` 的 `toQuery`）。
- 開發模式（`npm run dev`）沒有搜尋索引，搜尋功能需先 `npm run build` 再 `npm run preview`。
- Node 需 22.12 以上（Astro 6）。
