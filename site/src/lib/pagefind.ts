// Pagefind 載入與搜尋結果的共用處理（瀏覽器端）。
// 索引在 `npm run build` 時產生；開發模式（astro dev）下不存在。

type PF = {
  init: () => Promise<void>;
  options: (o: Record<string, unknown>) => Promise<void>;
  search: (q: string | null, o?: Record<string, unknown>) => Promise<{
    results: { id: string; data: () => Promise<PFData> }[];
    filters: Record<string, Record<string, number>>;
  }>;
  filters: () => Promise<Record<string, Record<string, number>>>;
  debouncedSearch?: unknown;
};
export type PFData = {
  url: string;
  excerpt: string;
  meta: Record<string, string>;
  filters: Record<string, string[]>;
};

// 索引位置在建置時決定（astro.config.mjs）：本機為網站內 /pagefind/，正式部署為 R2。
declare const __PAGEFIND_BASE__: string;
declare const __PAGEFIND_REMOTE__: boolean;

let pf: Promise<PF | null> | null = null;

export function loadPagefind(): Promise<PF | null> {
  if (pf) return pf;
  const url = `${__PAGEFIND_BASE__}pagefind.js`;
  pf = import(/* @vite-ignore */ url)
    .then(async (m: PF) => {
      // basePath：索引檔所在處；baseUrl：結果連結的根目錄（是網站本身，不是 R2）。
      // 索引在其他網域時，瀏覽器不允許跨網域的 Web Worker，直接在主執行緒搜尋。
      await m.options({ excerptLength: 40, basePath: __PAGEFIND_BASE__, baseUrl: import.meta.env.BASE_URL, noWorker: __PAGEFIND_REMOTE__ });
      await m.init();
      await m.filters(); // 預先載入篩選索引，搜尋結果才會帶各篩選項目的筆數
      return m;
    })
    .catch(() => null);
  return pf;
}

// 查詢字串轉換：中文連續字拆成相鄰兩字並編碼（與索引時 data.ts 的 cjkGrams 相同），英數詞維持原樣。
const CJK_RUN = /[\u3400-\u4dbf\u4e00-\u9fff]+/g;
const gramToken = (g: string) => "g" + [...g].map((c) => c.codePointAt(0)!.toString(16)).join("");
export function toQuery(q: string): string {
  const latin = q.replace(CJK_RUN, " ").trim();
  const grams: string[] = [];
  for (const run of q.match(CJK_RUN) ?? []) {
    const chars = [...run];
    if (chars.length === 1) grams.push(gramToken(chars[0]));
    for (let i = 0; i + 1 < chars.length; i++) grams.push(gramToken(chars[i] + chars[i + 1]));
  }
  return [...new Set(grams), latin].filter(Boolean).join(" ");
}

import { taxonSvg } from "./taxa";

const esc = (s: string) =>
  s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

export function resultHTML(d: PFData, opts: { excerpt?: boolean } = {}): string {
  const m = d.meta;
  const tags = [
    m.type ? `<span class="tag type">${esc(m.type)}</span>` : "",
    m.quality ? `<span class="tag q-${esc(m.qkey || "manual")}">${esc(m.quality)}</span>` : "",
  ].join("");
  // Pagefind 的摘錄會夾帶中文雙字索引代碼，因此改用建置時寫入的摘要開頭（meta.abs）
  const ex = opts.excerpt && m.abs ? `<div class="meta excerpt">${esc(m.abs)}⋯</div>` : "";
  return `<li class="result has-icon">
    <span class="r-icon">${taxonSvg(m.taxon || null, 26)}</span>
    <div>
      <a class="t" href="${esc(d.url)}">${esc(m.title || "")}</a>
      <div class="meta"><span class="mono">${esc(m.year || "")}</span><span>${esc(m.authors || "")}</span>${tags}</div>
      ${ex}
    </div>
  </li>`;
}
