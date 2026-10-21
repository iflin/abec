// 屆次的附加資訊：封面圖（pipeline/tools/build_covers.py 產生）、與會人數的顯示文字、官方分組。只在建置時執行。
import fs from "node:fs";
import path from "node:path";
import covers from "../data/covers.json";
import { groupYears } from "./insights";
import type { Conference } from "./data";

export type Cover = { year: number; kind: string; w: number; h: number; note: string };
const byYear = new Map((covers as Cover[]).map((c) => [c.year, c]));
export const coverOf = (year: number) => byYear.get(year);
export const allCovers = () => covers as Cover[];
export const COVER_KIND: Record<string, string> = { cover: "封面", "pdf-page": "封面", logo: "大會 logo", poster: "海報", visual: "主題頁" };

/** 與會人數的顯示文字，例如「約 665 人」「945 人以上」「約 400 人（事前預估）」 */
export function attendanceText(a: Conference["attendance"]): string | null {
  if (!a) return null;
  const n = a.count.toLocaleString();
  if (a.planned) return `約 ${n} 人（事前預估）`;
  if (a.lower) return `${n} 人以上`;
  if (a.approx) return `約 ${n} 人`;
  return `${n} 人`;
}

/** 某屆的官方學科分組（不含專題演講） */
export function officialGroups(year: number) {
  return groupYears().find((g) => g.year === year)?.groups.filter((g) => g.category !== "專題演講") ?? [];
}

/** 官方徵稿主題（data/extra/themes.tsv：2012 摘要總覽、2015 議題分類、2021 徵稿簡章） */
export type Theme = { code: string; name: string; name_en: string; oral: number | null; poster: number | null; source: string };
let _themes: Map<number, Theme[]> | null = null;
export function themesOf(year: number): Theme[] {
  if (!_themes) {
    _themes = new Map();
    const f = path.resolve(process.cwd(), "../data/extra/themes.tsv");
    if (fs.existsSync(f)) {
      const [head, ...rows] = fs.readFileSync(f, "utf-8").trim().split("\n").map((l) => l.split("\t"));
      const ix = (k: string) => head.indexOf(k);
      for (const r of rows) {
        const y = Number(r[ix("year")]);
        const num = (v: string) => (v ? Number(v) : null);
        _themes.set(y, [...(_themes.get(y) ?? []), { code: r[ix("code")], name: r[ix("name")], name_en: r[ix("name_en")],
          oral: num(r[ix("oral")]), poster: num(r[ix("poster")]), source: r[ix("source")] }]);
      }
    }
  }
  return _themes.get(year) ?? [];
}
