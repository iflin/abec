// 屆次的附加資訊：封面圖（pipeline/tools/build_covers.py 產生）、與會人數的顯示文字、官方分組。只在建置時執行。
import covers from "../data/covers.json";
import { groupYears } from "./insights";
import type { Conference } from "./data";

export type Cover = { year: number; kind: string; w: number; h: number; note: string };
const byYear = new Map((covers as Cover[]).map((c) => [c.year, c]));
export const coverOf = (year: number) => byYear.get(year);
export const allCovers = () => covers as Cover[];
export const COVER_KIND: Record<string, string> = { cover: "封面", "pdf-page": "封面", logo: "大會 logo", poster: "海報" };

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
