// 第 1 章：從 17 篇到 462 篇——粒子依年份堆成柱狀圖（口頭在下、海報在上）。
// 橫向畫面：年份沿 x 軸、柱子往上長，左側留給文字；直向畫面：年份由上而下、柱子往右長。
import type { Chapter, Ctx, LabelAnchor } from "../engine";

const STACK_RANK = [0, 3, 1, 2]; // 依發表形式的堆疊順序
const COLS = 5; // 每根柱子寬幾顆
const NOT_HELD = new Set([2025]); // 查無舉辦紀錄的年份（其餘缺漏年份標為「徵集中」）

type Geo = { s: number; x0: number; y0: number; slotW: number; maxRows: number; unitPx: number };
const cache = new WeakMap<Ctx, { key: string; geo: Geo; stack: Int32Array; slotOf: Int32Array; yearSlot: number[]; slotCount: number; gaps: number[] }>();

/** 柱狀圖的幾何（其他章節也用它決定粒子大小）。 */
export function chartGeometry(ctx: Ctx) {
  const key = `${ctx.W}x${ctx.H}`;
  const hit = cache.get(ctx);
  if (hit && hit.key === key) return hit;
  const { data, N } = ctx;
  const yearSlot: number[] = [];
  let slot = 0;
  data.years.forEach((y, k) => {
    if (k > 0) slot += y - data.years[k - 1] - 1; // 缺漏的年份（例如 2025）照實際年數留空位，一年一格
    yearSlot[k] = slot++;
  });
  const slotCount = slot;
  const gaps = data.years.map((y, k) => (k > 0 && y - data.years[k - 1] > 1 ? k : -1)).filter((k) => k > 0);
  const byYear: number[][] = data.years.map(() => []);
  for (let i = 0; i < N; i++) byYear[data.y[i]].push(i);
  const stack = new Int32Array(N), slotOf = new Int32Array(N);
  let maxCount = 0;
  for (const list of byYear) {
    list.sort((a, b) => STACK_RANK[data.t[a]] - STACK_RANK[data.t[b]] || a - b);
    list.forEach((i, k) => { stack[i] = k; slotOf[i] = yearSlot[data.y[i]]; });
    maxCount = Math.max(maxCount, list.length);
  }
  const slotW = COLS + (ctx.portrait ? 1 : 2);
  const maxRows = Math.ceil(maxCount / COLS);
  let s: number, x0: number, y0: number;
  if (!ctx.portrait) {
    s = Math.min((ctx.visW * 0.56) / (slotCount * slotW), (ctx.visH * 0.62) / maxRows);
    x0 = ctx.visW * 0.15 - (slotCount * slotW * s) / 2;
    y0 = -ctx.visH * 0.34;
  } else {
    s = Math.min((ctx.visW * 0.7) / maxRows, (ctx.visH * 0.6) / (slotCount * slotW));
    x0 = -ctx.visW * 0.3;
    y0 = ctx.visH * 0.19;
  }
  const entry = { key, geo: { s, x0, y0, slotW, maxRows, unitPx: ctx.H / ctx.visH }, stack, slotOf, yearSlot, slotCount, gaps };
  cache.set(ctx, entry);
  return entry;
}

/** 柱狀圖粒子的基準大小（像素）。 */
export const chartPointSize = (ctx: Ctx) => {
  const { geo } = chartGeometry(ctx);
  return Math.max(2.4, geo.s * geo.unitPx * 1.35);
};

export const growth: Chapter = {
  id: "growth",
  layout(ctx) {
    const { geo, stack, slotOf } = chartGeometry(ctx);
    const { s, x0, y0, slotW } = geo;
    const positions = new Float32Array(ctx.N * 3);
    for (let i = 0; i < ctx.N; i++) {
      const col = stack[i] % COLS, row = Math.floor(stack[i] / COLS);
      const along = (slotOf[i] * slotW + col) * s;
      positions[i * 3] = ctx.portrait ? x0 + row * s : x0 + along;
      positions[i * 3 + 1] = ctx.portrait ? y0 - along : y0 + row * s;
      positions[i * 3 + 2] = (ctx.seed[i] - 0.5) * 0.3;
    }
    return { positions, size: chartPointSize(ctx), jitter: 0.04 };
  },
  labels(ctx) {
    const { geo, yearSlot, gaps } = chartGeometry(ctx);
    const { s, x0, y0, slotW, maxRows } = geo;
    const out: LabelAnchor[] = [];
    ctx.data.years.forEach((y, k) => {
      if (!(k === 0 || k === ctx.data.years.length - 1 || y % 5 === 0)) return;
      const c = (yearSlot[k] * slotW + (COLS - 1) / 2) * s;
      out.push(ctx.portrait
        ? { text: String(y), cls: "side", at: [x0 - 0.5, y0 - c, 0] }
        : { text: String(y), at: [x0 + c, y0 - s * 2.2, 0] });
    });
    for (const k of gaps) {
      const from = ctx.data.years[k - 1] + 1, to = ctx.data.years[k] - 1;
      const yrs = from === to ? String(from) : `${from}–${String(to).slice(2)}`;
      const text = `${yrs}\n${[...Array(to - from + 1)].every((_, i) => NOT_HELD.has(from + i)) ? "未舉辦" : "徵集中"}`;
      // 空位的中心；標籤放在柱子頂端上方，不壓在相鄰的柱子上
      const c = ((yearSlot[k] - (to - from + 1) / 2 - 0.5) * slotW + (COLS - 1) / 2) * s;
      // 只缺一年（例如 2025）的空位只有一根柱子寬：橫向畫面改成直排、從底線往上寫在空位裡，
      // 否則放在最高柱的上方時會蓋到相鄰的柱子（2026 年正是最高的一根）
      const one = from === to;
      out.push(ctx.portrait
        ? { text, cls: "gap side", at: [x0 + maxRows * s + 0.6, y0 - c, 0] }
        : one
          ? { text: `${from} ${text.split("\n")[1]}`, cls: "gap vert", at: [x0 + c, y0 + s, 0] }
          : { text, cls: "gap", at: [x0 + c, y0 + maxRows * s + s * 3, 0] });
    }
    return out;
  },
};
