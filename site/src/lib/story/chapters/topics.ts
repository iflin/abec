// 第 5 章：研究主題的變遷——每一列是一個研究主題，每一欄是一屆；
// 那一屆屬於該主題的發表聚成一團光（面積＝篇數），看哪些主題何時出現、何時擴大。
// 主題依題目與關鍵字自動推定（pipeline/abec/topics.py）。
import type { Chapter, Ctx, LabelAnchor, Tip } from "../engine";
import { chartPointSize } from "./growth";

const hex = (h: string): [number, number, number] => {
  const n = parseInt(h.slice(1), 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
};
// 主題配色：自然觀察類偏綠、人與社會類偏琥珀
const COLORS = ["#7CF5B4", "#5FD3B5", "#4FB06D", "#62A8EE", "#B892F5", "#EC7FAE", "#A6D55B",
  "#E8743B", "#F2C14E", "#FFB547", "#F0997B", "#E0C27A", "#8FD6A0"].map(hex);

function grid(ctx: Ctx) {
  const rows = ctx.data.topics.length, cols = ctx.data.years.length;
  // 直向畫面左側留給主題名稱；橫向畫面從文字欄右緣再留出主題名稱的寬度（約 130px）開始，不被文字面板蓋住
  const px = ctx.visW / ctx.W;
  const textRight = (ctx.assets.textRight ?? 0) * px - ctx.visW / 2;
  const left = ctx.portrait ? -ctx.visW * 0.02 : Math.max(-ctx.visW * 0.08, textRight + 130 * px);
  const right = ctx.portrait ? ctx.visW * 0.46 : ctx.visW * 0.46;
  const top = ctx.portrait ? ctx.visH * 0.16 : ctx.visH * 0.36;
  const bottom = ctx.portrait ? -ctx.visH * 0.42 : -ctx.visH * 0.36;
  const cw = (right - left) / (cols - 1), rh = (top - bottom) / (rows - 1);
  return { left, top, cw, rh, rows, cols, bottom };
}

export const topics: Chapter = {
  id: "topics",
  layout(ctx) {
    const g = grid(ctx);
    const cell = new Map<string, number[]>();
    for (let i = 0; i < ctx.N; i++) {
      if (ctx.data.k[i] < 0) continue;
      const key = `${ctx.data.k[i]}:${ctx.data.y[i]}`;
      cell.set(key, [...(cell.get(key) ?? []), i]);
    }
    const max = Math.max(...[...cell.values()].map((l) => l.length));
    const R = Math.min(g.cw * 0.75, g.rh * 0.48);
    const golden = Math.PI * (3 - Math.sqrt(5));
    const positions = new Float32Array(ctx.N * 3);
    const colors = new Float32Array(ctx.N * 3);
    const alpha = new Float32Array(ctx.N);
    const r = ctx.rng(21);
    for (const [key, list] of cell) {
      const [ti, yi] = key.split(":").map(Number);
      const cx = g.left + yi * g.cw, cy = g.top - ti * g.rh;
      list.forEach((i, m) => {
        const rad = R * Math.sqrt(list.length / max) * Math.sqrt((m + 0.5) / list.length);
        const a = m * golden;
        positions.set([cx + Math.cos(a) * rad, cy + Math.sin(a) * rad, (r() - 0.5) * 0.3], i * 3);
        colors.set(COLORS[ti % COLORS.length], i * 3);
        alpha[i] = 1;
      });
    }
    for (let i = 0; i < ctx.N; i++) {
      if (ctx.data.k[i] >= 0) continue;
      positions.set([(r() * 2 - 1) * ctx.visW * 0.6, (r() * 2 - 1) * ctx.visH * 0.55, -25 - r() * 25], i * 3);
      colors.set([0.62, 0.79, 0.71], i * 3);
      alpha[i] = 0.14;
    }
    return { positions, colors, alpha, size: chartPointSize(ctx) * 0.8, jitter: 0.02 };
  },
  labels(ctx) {
    const g = grid(ctx);
    const out: LabelAnchor[] = ctx.data.topics.map((name, ti) => ({
      text: name, cls: "topic", at: [g.left - g.cw * 0.9, g.top - ti * g.rh, 0],
    }));
    ctx.data.years.forEach((y, k) => {
      if (k === 0 || k === ctx.data.years.length - 1 || y % 5 === 0) {
        out.push({ text: String(y), at: [g.left + k * g.cw, g.bottom - g.rh * 0.8, 0] });
      }
    });
    return out;
  },
  tip(i, ctx): Tip | null {
    const k = ctx.data.k[i];
    return { kicker: `${ctx.data.years[ctx.data.y[i]]}・${k >= 0 ? ctx.data.topics[k] : "未分類主題"}`, text: ctx.data.title[i], href: "" };
  },
};
