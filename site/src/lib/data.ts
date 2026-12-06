// 讀取 pipeline 產生的資料（repo 根目錄的 data/）。只在建置時執行。
import fs from "node:fs";
import path from "node:path";

const DATA_DIR = path.resolve(process.cwd(), "../data");

export type Author = { name: string; presenter: boolean; affil?: number[]; corresponding?: boolean; pid?: string };
export type Presentation = {
  id: string;
  year: number;
  type: "oral" | "poster" | "keynote" | "unknown";
  code: string | null;
  session: string | null;
  competition: boolean | null;
  award: string | null;
  month: number | null;
  day: number | null;
  title: string;
  title_en: string | null;
  authors: Author[];
  affiliation: string | null;
  species: string[];
  abstract: string | null;
  abstract_en?: string | null;
  keywords?: string[];
  keywords_en?: string[];
  affiliations?: string[];
  authors_en?: Author[];
  source_level?: "original" | "manual+ocr_abstract" | "manual";
  abstract_level?: "digital" | "ocr" | "none";
  source_original?: { file: string; page: number | string } | null;
  page_images?: string[];
  ocr_suspects?: unknown[];
  merged_ids?: string[];
  taxa?: string[];
  taxa_primary?: string | null;
  topic?: string | null;
  topics?: string[];
  flags: string[];
  source: { file: string; sheet?: string; row: number };
};
export type Conference = {
  year: number;
  edition: number | null;
  edition_note: string;
  name: string | null;
  dates: string[];
  city: string | null;
  site: string | null;
  organizer: string | null;
  coords: [number, number] | null;
  note: string | null;
  /** 與會人數（pipeline/abec/groups.py 依原始資料清點；kind 為官方宣布人數／報名名單計數／與會名單計數／推估） */
  /** 舉辦形式：實體／線上／大部分線上 */
  mode?: string;
  /** false：查無舉辦（例如 2025） */
  held?: boolean;
  attendance?: { count: number; kind: string; note: string; approx: boolean; planned: boolean; lower: boolean } | null;
};

function read<T>(file: string): T {
  return JSON.parse(fs.readFileSync(path.join(DATA_DIR, file), "utf-8"));
}

let _p: Presentation[] | null = null;
let _c: Conference[] | null = null;
export const presentations = () => (_p ??= read<Presentation[]>("presentations.json"));
export const conferences = () => (_c ??= read<Conference[]>("conferences.json"));
export const conferenceByYear = (y: number) => conferences().find((c) => c.year === y);

export const TYPE_LABEL: Record<Presentation["type"], string> = {
  oral: "口頭報告",
  poster: "海報",
  keynote: "專題演講",
  unknown: "形式未定",
};
export const TYPE_ORDER: Presentation["type"][] = ["keynote", "oral", "poster", "unknown"];

// 資料品質標籤（依 pipeline 的 source_level／abstract_level）
export type Quality = { key: "original" | "ocr" | "manual"; label: string; hint: string };
export function quality(p: Presentation): Quality {
  if (p.source_level === "original" && p.abstract_level === "ocr")
    return { key: "ocr", label: "OCR 摘要", hint: "原稿文字層損毀或沒有文字層，題目、作者與摘要都由原稿辨識（OCR）而來，可能有錯字" };
  if (p.source_level === "original")
    return { key: "original", label: "原稿轉出", hint: "由原始摘要集或議程的文字直接轉出，並與人工整理比對過" };
  if (p.source_level === "manual+ocr_abstract")
    return { key: "ocr", label: "OCR 摘要", hint: "題目與作者沿用人工整理；摘要由掃描辨識（OCR）而來，可能有錯字" };
  return { key: "manual", label: "人工整理", hint: "沿用過去人工整理的資料，尚未與原始檔比對" };
}

export const hasAbstract = (p: Presentation) => !!(p.abstract || p.abstract_en);

// 原稿頁面圖網址：pipeline 設了 R2 base_url 時是完整網址；
// 否則是相對於 data/ 的路徑，只有本機有 data/pages/ 時才會（由 scripts/copy-pages.mjs）複製進網站。
const LOCAL_PAGES = fs.existsSync(path.join(DATA_DIR, "pages"));
export function pageImages(p: Presentation): string[] {
  return (p.page_images ?? []).flatMap((u) =>
    /^https?:\/\//.test(u) ? [u] : LOCAL_PAGES && fs.existsSync(path.join(DATA_DIR, u)) ? [withBase(u)] : []);
}

/** 第一張原稿頁面圖的縮圖網址（單篇頁的「原稿」小卡用）。本機沒有縮圖檔時用原圖。 */
export function pageThumb(p: Presentation): string | undefined {
  const u = pageImages(p)[0];
  const rel = u?.match(/pages\/\d{4}\/[^/]+\.avif$/)?.[0];
  if (!u || !rel) return u;
  const t = rel.replace(/\.avif$/, ".thumb.avif");
  return LOCAL_PAGES && fs.existsSync(path.join(DATA_DIR, t)) ? u.replace(/\.avif$/, ".thumb.avif") : u;
}

// 每篇在該屆中的序號與該屆篇數（建置時算一次）
let _yearIndex: Map<string, [number, number]> | null = null;
export function yearIndex(p: Presentation): [number, number] {
  if (!_yearIndex) {
    _yearIndex = new Map();
    const byYear = new Map<number, Presentation[]>();
    for (const x of presentations()) byYear.set(x.year, [...(byYear.get(x.year) ?? []), x]);
    for (const list of byYear.values()) list.forEach((x, i) => _yearIndex!.set(x.id, [i + 1, list.length]));
  }
  return _yearIndex.get(p.id) ?? [0, 0];
}

export const authorNames = (p: Presentation) => p.authors.map((a) => a.name).join("、");

const SITE = "https://cabe.tw";
const pageUrl = (p: Presentation) => `${SITE}/p/${p.id}/`;
const form = (p: Presentation) => [p.type !== "unknown" ? TYPE_LABEL[p.type] : "", (p.code ?? "").replace(/\s*專題演講$/, "")].filter(Boolean).join(" ");
/** 中文引用格式：作者（年）。題目［形式 編號］。研討會名稱，地點。網址 */
export function citation(p: Presentation): string {
  const c = conferenceByYear(p.year);
  const who = p.authors.length ? authorNames(p) : "（作者不詳）";
  const where = [c?.name ?? `${p.year} 動物行為暨生態研討會`, c?.city, c?.site].filter(Boolean).join("，");
  const f = form(p);
  return `${who}（${p.year}）。${p.title}${f ? `［${f}］` : ""}。${where}。${pageUrl(p)}`;
}
const TYPE_EN: Record<string, string> = { oral: "Oral presentation", poster: "Poster presentation", keynote: "Keynote speech", unknown: "Conference presentation" };
/** APA 第 7 版（研討會發表） */
export function citationAPA(p: Presentation): string {
  const c = conferenceByYear(p.year);
  const who = p.authors.length ? p.authors.map((a) => a.name).join("、") : "（作者不詳）";
  const conf = c?.name ?? `${p.year} 動物行為暨生態研討會`;
  return `${who}（${p.year}）。${p.title}［${TYPE_EN[p.type] ?? TYPE_EN.unknown}］。${conf}${c?.city ? `，${c.city}` : ""}，台灣。${pageUrl(p)}`;
}
/** BibTeX（@inproceedings） */
export function citationBibTeX(p: Presentation): string {
  const c = conferenceByYear(p.year);
  const esc = (s: string) => s.replace(/[{}\\]/g, "");
  const fields = [
    ["author", p.authors.map((a) => a.name).join(" and ") || "Unknown"],
    ["title", p.title], ["booktitle", c?.name ?? `${p.year} 動物行為暨生態研討會`], ["year", String(p.year)],
    ["address", [c?.city, "Taiwan"].filter(Boolean).join(", ")], ["note", form(p)], ["url", pageUrl(p)],
  ].filter(([, v]) => v);
  return `@inproceedings{cabe${p.id.replace(/[^A-Za-z0-9]/g, "")},\n${fields.map(([k, v]) => `  ${k} = {${esc(v)}}`).join(",\n")}\n}`;
}

export const withBase = (p: string) => `${import.meta.env.BASE_URL}${p.replace(/^\//, "")}`;

// 中文搜尋輔助：Pagefind 對中文的斷詞在索引與查詢時不一致（「臺灣獼猴」搜「獼猴」會找不到），
// 因此把題目、作者、物種等文字的每個中文字與相鄰兩字編成 ASCII 代碼（例如「獼猴」→ g737c7334）
// 另外寫進索引；查詢時用相同規則轉換（見 lib/pagefind.ts 的 toQuery），避開斷詞問題。
import { fold } from "./variants";
const CJK_RUN = /[\u3400-\u4dbf\u4e00-\u9fff]+/g;
export const gramToken = (g: string) => "g" + [...g].map((c) => c.codePointAt(0)!.toString(16)).join("");
export function cjkGrams(text: string): string {
  const out = new Set<string>();
  for (const run of fold(text).match(CJK_RUN) ?? []) {
    const chars = [...run];
    for (let i = 0; i < chars.length; i++) {
      out.add(gramToken(chars[i]));
      if (i + 1 < chars.length) out.add(gramToken(chars[i] + chars[i + 1]));
    }
  }
  return [...out].join(" ");
}

/** 這一篇只記錄了報告人（例如 2022 年的議程），作者名單不完整：作者數、合作統計要排除。 */
export const presenterOnly = (p: { flags?: string[] }) => !!p.flags?.includes("authors_from_presenter_only");
