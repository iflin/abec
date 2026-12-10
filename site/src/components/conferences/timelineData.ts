// 歷屆研討會遷徙航線（Flyway.astro）的每年資料：沿用 conferences()、presentations() 篇數與 public/story/terrain.json 的會場座標，不另存資料。
import fs from "node:fs";
import { CONF_ONLY } from "../../lib/scope";
import path from "node:path";
import { conferences, presentations, withBase } from "../../lib/data";

export type YearStatus = "ok" | "nodata" | "missing" | "notheld";

export type YearRow = {
  year: number;
  /** 「第 28 屆」「第零屆」「屆次待確認」；缺漏年份為 null */
  edition: string | null;
  city: string | null;
  site: string | null;
  mode: string | null;
  /** 已整理的發表篇數 */
  n: number;
  /**
   * ok：有發表資料；nodata：有這一屆但尚無篇目（1986）；
   * missing：資料徵集中（1987–1992，資料庫裡沒有這一屆）；notheld：查無舉辦（2025）
   */
  status: YearStatus;
  /** 與歷屆總覽相同：資料庫裡有這一屆且有舉辦，才連到那一屆的頁面 */
  href: string | null;
  /** 地形圖上的位置（0–1，與 terrain-paper.webp 對齊；超出 0–1 代表在圖幅外，例如澎湖） */
  u: number | null;
  v: number | null;
};

export function timelineYears(): YearRow[] {
  const counts = new Map<number, number>();
  for (const p of presentations()) counts.set(p.year, (counts.get(p.year) ?? 0) + 1);
  const cs = conferences();
  const byYear = new Map(cs.map((c) => [c.year, c]));
  const terrain = JSON.parse(fs.readFileSync(path.resolve("public/story/terrain.json"), "utf-8"));
  const venue = new Map<number, { u: number; v: number }>();
  for (const v of terrain.venues as { year: number; u: number; v: number }[]) venue.set(v.year, { u: v.u, v: v.v });

  const first = 1986, last = Math.max(...cs.map((c) => c.year));
  const rows: YearRow[] = [];
  for (let y = first; y <= last; y++) {
    const c = byYear.get(y);
    const n = counts.get(y) ?? 0;
    const at = venue.get(y);
    if (!c) {
      rows.push({ year: y, edition: null, city: null, site: null, mode: null, n: 0, status: "missing", href: null, u: null, v: null });
      continue;
    }
    const held = c.held !== false;
    rows.push({
      year: y,
      edition: c.edition ? `第 ${c.edition} 屆` : y === 1986 ? "第零屆" : held ? "屆次待確認" : null,
      city: c.city,
      site: c.site,
      mode: c.mode && c.mode !== "實體" ? c.mode : null,
      n,
      status: !held ? "notheld" : n ? "ok" : "nodata",
      href: held && !CONF_ONLY ? withBase(`conferences/${y}/`) : null,
      u: at?.u ?? null,
      v: at?.v ?? null,
    });
  }
  return rows;
}

/** 地點文字：沿用單屆頁的「縣市・會場」寫法 */
export const placeText = (r: YearRow) => (r.site ? `${r.city ?? ""}${r.city ? "・" : ""}${r.site}` : "");

/** 篇數文字 */
export function countText(r: YearRow): string {
  if (r.status === "missing") return "資料缺";
  if (r.status === "notheld") return "未舉辦";
  if (r.status === "nodata") return r.year === 1986 ? "16 場報告（篇目資料缺）" : "篇目資料缺";
  return `${r.n.toLocaleString()} 篇`;
}

/** 提示框文字：「2017・第 28 屆：高雄市・中山大學、319 篇」（第一個「：」前是小標） */
export function tipText(r: YearRow): string {
  if (r.status === "missing") return `${r.year}：資料缺（議程與摘要集徵集中）`;
  if (r.status === "notheld") return `${r.year}：未舉辦（查無舉辦紀錄）`;
  return `${r.year}・${r.edition}：${placeText(r) || "地點待確認"}、${countText(r)}${r.mode ? `（${r.mode}）` : ""}`;
}
