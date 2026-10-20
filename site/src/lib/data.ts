// 讀取 pipeline 產生的資料（repo 根目錄的 data/）。只在建置時執行。
import fs from "node:fs";
import path from "node:path";

const DATA_DIR = path.resolve(process.cwd(), "../data");

export type Author = { name: string; presenter: boolean };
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
  keywords?: string[];
  source_level?: "original" | "manual";
  abstract_level?: string;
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

// 資料品質：P4／P8 會在紀錄上加 source_level；尚未比對原始檔的都是「人工整理」。
export function quality(p: Presentation): { key: string; label: string; hint: string } {
  if (p.source_level === "original")
    return { key: "original", label: "原始檔轉出", hint: "由原始摘要集或議程重新轉出" };
  if (p.year === 2026)
    return { key: "parsed", label: "自動解析", hint: "由摘要集自動解析，尚未逐筆校對" };
  return { key: "manual", label: "人工整理", hint: "沿用過去人工整理的資料，尚未與原始檔比對" };
}

export const authorNames = (p: Presentation) => p.authors.map((a) => a.name).join("、");

export function citation(p: Presentation): string {
  const c = conferenceByYear(p.year);
  const who = p.authors.length ? authorNames(p) : "（作者不詳）";
  const where = [c?.name ?? `${p.year} 動物行為暨生態研討會`, c?.site].filter(Boolean).join("，");
  return `${who}（${p.year}）。${p.title}。${where}。`;
}

export const withBase = (p: string) => `${import.meta.env.BASE_URL}${p.replace(/^\//, "")}`;

// 中文搜尋輔助：Pagefind 對中文的斷詞在索引與查詢時不一致（「臺灣獼猴」搜「獼猴」會找不到），
// 因此把題目、作者、物種等文字的每個中文字與相鄰兩字編成 ASCII 代碼（例如「獼猴」→ g737c7334）
// 另外寫進索引；查詢時用相同規則轉換（見 lib/pagefind.ts 的 toQuery），避開斷詞問題。
const CJK_RUN = /[\u3400-\u4dbf\u4e00-\u9fff]+/g;
export const gramToken = (g: string) => "g" + [...g].map((c) => c.codePointAt(0)!.toString(16)).join("");
export function cjkGrams(text: string): string {
  const out = new Set<string>();
  for (const run of text.match(CJK_RUN) ?? []) {
    const chars = [...run];
    for (let i = 0; i < chars.length; i++) {
      out.add(gramToken(chars[i]));
      if (i + 1 < chars.length) out.add(gramToken(chars[i] + chars[i + 1]));
    }
  }
  return [...out].join(" ");
}
