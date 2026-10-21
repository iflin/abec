// 研究地點（pipeline/tools/build_places.py 產生的 src/data/places.json）。只在建置時執行。
import data from "../data/places.json";

export type Place = {
  name: string; level: "site" | "town" | "village" | "county"; approx: boolean;
  lon: number; lat: number; u: number; v: number; inMap: boolean; n: number; years: [number, number]; ids: string[];
};
export const places = () => (data as { places: Place[] }).places;

let _byPaper: Map<string, Place[]> | null = null;
/** 某篇發表的研究地點（縣市層級排在最後） */
export function placesOf(id: string): Place[] {
  if (!_byPaper) {
    _byPaper = new Map();
    for (const p of places()) for (const i of p.ids) _byPaper.set(i, [...(_byPaper.get(i) ?? []), p]);
    for (const list of _byPaper.values()) list.sort((a, b) => (a.level === "county" ? 1 : 0) - (b.level === "county" ? 1 : 0));
  }
  return _byPaper.get(id) ?? [];
}

/** 地形圖範圍外的離島群 */
export function offMapGroup(p: Place): string {
  if (p.lat < 12) return "太平島";
  if (p.lon < 117.5) return "東沙";
  if (p.lat > 25.8) return "馬祖";
  if (p.lon < 118.6) return "金門";
  return "澎湖";
}
export const OFFMAP_ORDER = ["馬祖", "金門", "澎湖", "東沙", "太平島"];
export const placeSlug = (name: string) => encodeURIComponent(name);
