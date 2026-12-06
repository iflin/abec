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
let filtersLoaded: Promise<unknown> = Promise.resolve();

export function loadPagefind(): Promise<PF | null> {
  if (pf) return pf;
  const url = `${__PAGEFIND_BASE__}pagefind.js`;
  pf = import(/* @vite-ignore */ url)
    .then(async (m: PF) => {
      // basePath：索引檔所在處；baseUrl：結果連結的根目錄（是網站本身，不是 R2）。
      // 索引在其他網域時，瀏覽器不允許跨網域的 Web Worker，直接在主執行緒搜尋。
      await m.options({ excerptLength: 40, basePath: __PAGEFIND_BASE__, baseUrl: import.meta.env.BASE_URL, noWorker: __PAGEFIND_REMOTE__ });
      await m.init();
      // 篩選索引（各篩選項目的筆數用）在背景載入，不擋第一次搜尋；載完後由 whenFiltersLoaded 通知
      filtersLoaded = m.filters().catch(() => {});
      return m;
    })
    .catch(() => null);
  return pf;
}

/** 篩選索引載入完成（之後的搜尋結果才有完整的各篩選項目筆數） */
export const whenFiltersLoaded = () => filtersLoaded;

// 查詢字串轉換：中文連續字拆成相鄰兩字並編碼（與索引時 data.ts 的 cjkGrams 相同），英數詞維持原樣。
const CJK_RUN = /[\u3400-\u4dbf\u4e00-\u9fff]+/g;
const gramToken = (g: string) => "g" + [...g].map((c) => c.codePointAt(0)!.toString(16)).join("");
export function toQuery(q: string): string {
  q = fold(q);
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
import { fold } from "./variants";

const esc = (s: string) =>
  s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

// 關鍵字標示：以空白分詞；中文詞另外拆成相鄰兩字（與搜尋時的雙字索引相同），比對時忽略異體字與大小寫。
export function hlTerms(q: string): string[] {
  const out = new Set<string>();
  for (const w of fold(q).toLowerCase().split(/\s+/).filter(Boolean)) {
    out.add(w);
    for (const run of w.match(CJK_RUN) ?? []) {
      const c = [...run];
      if (c.length === 1) out.add(run);
      for (let i = 0; i + 1 < c.length; i++) out.add(c[i] + c[i + 1]);
    }
  }
  return [...out];
}
/** 跳脫 HTML 後，把符合關鍵字的片段包上 <mark> */
export function highlight(text: string, terms: string[]): string {
  if (!terms.length || !text) return esc(text);
  const chars = [...text];
  const norm = chars.map((c) => fold(c).toLowerCase()[0] ?? c);
  const hit = new Array<boolean>(chars.length).fill(false);
  const hay = norm.join("");
  // norm 每個元素都是單一 UTF-16 單位（中文、英數皆是），所以字串位置與陣列位置相同
  const simple = norm.every((c) => c.length === 1);
  for (const t of terms) {
    if (!simple) break;
    for (let i = hay.indexOf(t); i >= 0; i = hay.indexOf(t, i + 1)) for (let k = i; k < i + t.length; k++) hit[k] = true;
  }
  let html = "", open = false;
  chars.forEach((c, i) => {
    if (hit[i] && !open) { html += "<mark>"; open = true; }
    if (!hit[i] && open) { html += "</mark>"; open = false; }
    html += esc(c);
  });
  return open ? html + "</mark>" : html;
}

export function resultHTML(d: PFData, opts: { excerpt?: boolean; hl?: string[] } = {}): string {
  const m = d.meta;
  const tags = [
    m.type ? `<span class="tag type">${esc(m.type)}</span>` : "",
    m.quality ? `<span class="tag q-${esc(m.qkey || "manual")}">${esc(m.quality)}</span>` : "",
  ].join("");
  // Pagefind 的摘錄會夾帶中文雙字索引代碼，因此改用建置時寫入的摘要開頭（meta.abs）
  const ex = opts.excerpt && m.abs ? `<div class="meta excerpt">${highlight(m.abs, opts.hl ?? [])}⋯</div>` : "";
  return `<li class="result has-icon">
    <span class="r-icon">${taxonSvg(m.taxon || null, 26)}</span>
    <div>
      <a class="t" href="${esc(d.url)}">${highlight(m.title || "", opts.hl ?? [])}</a>
      <div class="meta"><span class="mono">${esc(m.year || "")}</span><span>${esc(m.authors || "")}</span>${tags}</div>
      ${ex}
    </div>
  </li>`;
}

// ---- 實體捷徑：查詢符合研究者、物種、研究單位的名稱時，在結果上方給直接前往的連結 ----
type Ent = [string, string, number];
let ents: Promise<Record<"people" | "species" | "institutions", Ent[]> | null> | null = null;
const ENT_LABEL = { people: "研究者", species: "物種", institutions: "研究單位" } as const;
/** 研究者、物種、單位名稱清單；搜尋頁一開啟就先下載，與搜尋索引並行 */
export function prefetchEntities() {
  ents ??= fetch(`${import.meta.env.BASE_URL}search-entities.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  return ents;
}
export async function entityShortcuts(q: string): Promise<string> {
  const k = fold(q.trim()).toLowerCase();
  if ([...k].length < 2) return "";
  const data = await prefetchEntities();
  if (!data) return "";
  const out: string[] = [];
  for (const type of ["people", "species", "institutions"] as const) {
    const hits = data[type].map(([names, href, n]) => {
      let score = 0;
      for (const raw of names.split("｜")) {
        const nm = fold(raw).toLowerCase();
        if (!nm) continue;
        const s = nm === k ? 4 : nm.startsWith(k) ? 3 : [...nm].length >= 2 && k.includes(nm) ? 2 : nm.includes(k) ? 1 : 0;
        score = Math.max(score, s);
      }
      return { name: names.split("｜")[0], href, n, score };
    }).filter((h) => h.score > 0).sort((a, b) => b.score - a.score || b.n - a.n).slice(0, 3);
    for (const h of hits) {
      out.push(`<a class="ent" href="${esc(import.meta.env.BASE_URL + h.href)}"><span class="ent-k">${ENT_LABEL[type]}</span>${esc(h.name)}<span class="ent-n">${h.n} 篇</span></a>`);
    }
  }
  return out.join("");
}

// 編輯距離（只用在短名稱上）
function dist(a: string[], b: string[]): number {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++)
    d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length][b.length];
}

/** 搜尋建議：查詢詞是物種別名時給正式名（「豹貓」→「石虎」）；沒有結果時找只差一個字的物種或研究者名（「黑面批鷺」→「黑面琵鷺」）。 */
export async function suggestions(q: string): Promise<{ alias: string | null; near: string[] }> {
  const k = fold(q.trim()).toLowerCase();
  const data = await prefetchEntities();
  if (!data || [...k].length < 2) return { alias: null, near: [] };
  let alias: string | null = null;
  const near = new Map<string, number>();
  const kc = [...k];
  for (const type of ["species", "people"] as const) {
    for (const [names, , n] of data[type]) {
      const list = names.split("｜");
      const main = list[0];
      for (const raw of list) {
        const nm = fold(raw).toLowerCase();
        if (!nm) continue;
        if (nm === k && raw !== main && fold(main).toLowerCase() !== k) alias ??= main;
        const nc = [...nm];
        if (Math.abs(nc.length - kc.length) <= 1 && nc.length >= 2 && nm !== k) {
          const lim = nc.length <= 3 ? 1 : 2;
          if (dist(kc, nc) <= lim) near.set(main, Math.max(near.get(main) ?? 0, n));
        }
      }
    }
  }
  return { alias, near: [...near.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([s]) => s) };
}
