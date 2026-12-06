// 第 3 章：研究什麼——粒子依分類群聚成星團（3a），再沿年代排開看組成的變化（3b）。
// 分類群依題目、物種欄位中的物種名對照 TaiCOL 判斷，找不到時依題目與關鍵字推定（pipeline/abec/taxa.py）。標不出來的（跨類群、方法、教育、經營管理等）
// 在故事裡稱為「其他」：3a 淡化成背景星塵，3b 當成一個類群疊在每根柱子最上面。
import type { Chapter, Ctx, LabelAnchor, Tip } from "../engine";
import { chartGeometry, chartPointSize } from "./growth";
import { TAXON_DARK } from "../../taxa";

// 夜林上的分類群配色（sRGB 0–1，著色器不做色彩空間轉換）
const hex = (h: string): [number, number, number] => {
  const n = parseInt(h.slice(1), 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
};
export const TAXON_COLORS: [number, number, number][] = TAXON_DARK.map(hex);  // 全站固定的分類群資料色（lib/taxa.ts）
const NONE = hex("#3a6b60"); // 3a 背景星塵
const OTHER = hex("#8F9886"); // 3b「其他」：原 #8FA39B 在綠色盲下與昆蟲太接近，改為與九色 ΔE 都 ≥ 12 的灰
export const OTHER_HEX = "#8F9886";
export const OTHER_NAME = "其他";
export const taxonColorHex = TAXON_DARK;

function colors(ctx: Ctx, rest = NONE) {
  const out = new Float32Array(ctx.N * 3);
  for (let i = 0; i < ctx.N; i++) out.set(ctx.data.x[i] >= 0 ? TAXON_COLORS[ctx.data.x[i]] : rest, i * 3);
  return out;
}

/** 星團中心：橫向畫面排在右側 3×3，直向畫面排在下方 3×3。
 *  同一排的星團底部對齊（base），標籤都在 base 下方同一條線上，不會因星團大小而高低不一。 */
function centers(ctx: Ctx) {
  const n = ctx.data.taxa.length;
  const cols = 3, rows = Math.ceil(n / cols);
  // 橫向畫面：星團區原本是 -0.11～0.45 visW；文字欄較寬（平板）時左緣往右讓到文字欄外
  const px = ctx.visW / ctx.W;
  const leftEdge = ctx.portrait ? 0 : Math.max(-ctx.visW * 0.11, (ctx.assets.textRight ?? 0) * px - ctx.visW / 2 + 16 * px);
  const areaW = ctx.portrait ? ctx.visW * 0.92 : ctx.visW * 0.45 - leftEdge;
  const areaH = ctx.portrait ? ctx.visH * 0.62 : ctx.visH * 0.8;
  const cx0 = ctx.portrait ? 0 : (leftEdge + ctx.visW * 0.45) / 2;
  const cy0 = ctx.portrait ? -ctx.visH * 0.12 : -ctx.visH * 0.02;
  const cw = areaW / cols, ch = areaH / rows;
  // 依篇數由多到少排位置
  const order = ctx.data.taxa.map((t, k) => ({ k, c: t.count })).sort((a, b) => b.c - a.c).map((o) => o.k);
  const cell = Math.min(cw, ch);
  const max = Math.max(...ctx.data.taxa.map((t) => t.count));
  const R = cell * 0.36; // 最大星團半徑
  const pos: [number, number][] = new Array(n), rad: number[] = new Array(n), base: number[] = new Array(n);
  order.forEach((k, slot) => {
    const c = slot % cols, r = Math.floor(slot / cols);
    const rowY = cy0 + ((rows - 1) / 2 - r) * ch;
    rad[k] = R * Math.sqrt(ctx.data.taxa[k].count / max);
    base[k] = rowY - R;
    pos[k] = [cx0 + (c - (cols - 1) / 2) * cw, base[k] + rad[k]];
  });
  return { pos, rad, base };
}

export const taxaClusters: Chapter = {
  id: "taxa",
  layout(ctx) {
    const { pos, rad: radOf } = centers(ctx);
    const seen = new Array(ctx.data.taxa.length).fill(0);
    const positions = new Float32Array(ctx.N * 3);
    const alpha = new Float32Array(ctx.N);
    const r = ctx.rng(9);
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < ctx.N; i++) {
      const k = ctx.data.x[i];
      if (k < 0) {
        // 其他（未歸入任何類群）：散在背景
        positions.set([(r() * 2 - 1) * ctx.visW * 0.6, (r() * 2 - 1) * ctx.visH * 0.55, -25 - r() * 30], i * 3);
        alpha[i] = 0.18;
        continue;
      }
      const n = seen[k]++;
      const total = ctx.data.taxa[k].count;
      const rad = radOf[k] * Math.sqrt((n + 0.5) / total); // 向日葵排列，面積 ∝ 篇數
      const a = n * golden;
      positions.set([pos[k][0] + Math.cos(a) * rad, pos[k][1] + Math.sin(a) * rad, (r() - 0.5) * 1.2], i * 3);
      alpha[i] = 1;
    }
    return { positions, colors: colors(ctx), alpha, size: chartPointSize(ctx) * 1.15, jitter: 0.08 };
  },
  labels(ctx) {
    const { pos, base } = centers(ctx);
    return ctx.data.taxa.map((t, k): LabelAnchor => {
      const top = t.top.length ? `\n${t.top.slice(0, ctx.portrait ? 1 : 2).join("、")}` : "";
      return { text: `${t.name}・${t.count}${top}`, cls: "taxon", icon: t.key, at: [pos[k][0], base[k] - 0.25, 0] };
    });
  },
  tip(i, ctx): Tip | null {
    const k = ctx.data.x[i];
    if (k < 0) return { kicker: `${OTHER_NAME}・${ctx.data.years[ctx.data.y[i]]}`, text: ctx.data.title[i], href: "" };
    const t = ctx.data.taxa[k];
    // 點選進入該分類群頁
    return { kicker: `${t.name}・${t.count} 篇・點一下看全部`, text: ctx.data.title[i], href: `${ctx.assets.base}taxa/${t.key}/` };
  },
};

/** 3b：與第 1 章相同的年份柱狀圖，但每根柱子依分類群分層、上色，看組成隨年代的變化。 */
export const taxaTime: Chapter = {
  id: "taxa-time",
  layout(ctx) {
    const { geo, slotOf } = chartGeometry(ctx);
    const { s, x0, y0, slotW } = geo;
    const COLS = 5;
    // 每年依分類群排序（「其他」放最上面）
    const byYear = new Map<number, number[]>();
    for (let i = 0; i < ctx.N; i++) byYear.set(ctx.data.y[i], [...(byYear.get(ctx.data.y[i]) ?? []), i]);
    const stack = new Int32Array(ctx.N);
    for (const list of byYear.values()) {
      list.sort((a, b) => ((ctx.data.x[a] + 10) % 10) - ((ctx.data.x[b] + 10) % 10) || a - b);
      list.forEach((i, k) => (stack[i] = k));
    }
    const positions = new Float32Array(ctx.N * 3);
    const alpha = new Float32Array(ctx.N);
    for (let i = 0; i < ctx.N; i++) {
      const col = stack[i] % COLS, row = Math.floor(stack[i] / COLS);
      const along = (slotOf[i] * slotW + col) * s;
      positions[i * 3] = ctx.portrait ? x0 + row * s : x0 + along;
      positions[i * 3 + 1] = ctx.portrait ? y0 - along : y0 + row * s;
      positions[i * 3 + 2] = (ctx.seed[i] - 0.5) * 0.3;
      alpha[i] = ctx.data.x[i] >= 0 ? 1 : 0.7;
    }
    return { positions, colors: colors(ctx, OTHER), alpha, size: chartPointSize(ctx), jitter: 0.04 };
  },
  labels(ctx) {
    const { geo, yearSlot } = chartGeometry(ctx);
    const { s, x0, y0, slotW } = geo;
    const out: LabelAnchor[] = [];
    ctx.data.years.forEach((y, k) => {
      if (!(k === 0 || k === ctx.data.years.length - 1 || y % 5 === 0)) return;
      const c = (yearSlot[k] * slotW + 2) * s;
      out.push(ctx.portrait
        ? { text: String(y), cls: "side", at: [x0 - 0.5, y0 - c, 0] }
        : { text: String(y), at: [x0 + c, y0 - s * 2.2, 0] });
    });
    return out;
  },
  tip(i, ctx): Tip | null {
    const k = ctx.data.x[i];
    const name = k >= 0 ? ctx.data.taxa[k].name : OTHER_NAME;
    return { kicker: `${ctx.data.years[ctx.data.y[i]]}・${name}`, text: ctx.data.title[i], href: "" };
  },
};
