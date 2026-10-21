// 第 6 章：進入資料庫——粒子收束成畫面中央搜尋框的光框。
import type { Chapter } from "../engine";
import { chartPointSize } from "./growth";

export const finale: Chapter = {
  id: "finale",
  layout(ctx) {
    const r = ctx.rng(7);
    // 尺寸與位置對齊真正的搜尋框（Story.astro 量測後放在 assets.finaleBox；沒有時假設在畫面正中央）
    const unitPx = ctx.H / ctx.visH;
    const box = ctx.assets.finaleBox as { cx: number; cy: number; w: number; h: number } | undefined;
    const bw = (box?.w ?? Math.min(560, ctx.W - 32)) / unitPx + 0.8, bh = (box?.h ?? 60) / unitPx + 0.8;
    const ox = box ? (box.cx - ctx.W / 2) / unitPx : 0, oy = box ? -(box.cy - ctx.H / 2) / unitPx : 0;
    const per = 2 * (bw + bh);
    const positions = new Float32Array(ctx.N * 3);
    for (let i = 0; i < ctx.N; i++) {
      let d = ((i * 0.618034) % 1) * per;
      let x: number, y: number;
      if (d < bw) { x = -bw / 2 + d; y = bh / 2; }
      else if ((d -= bw) < bh) { x = bw / 2; y = bh / 2 - d; }
      else if ((d -= bh) < bw) { x = bw / 2 - d; y = -bh / 2; }
      else { d -= bw; x = -bw / 2; y = -bh / 2 + d; }
      positions[i * 3] = ox + x + (r() - 0.5) * 0.35;
      positions[i * 3 + 1] = oy + y + (r() - 0.5) * 0.35;
      positions[i * 3 + 2] = (r() - 0.5) * 0.4;
    }
    return { positions, size: chartPointSize(ctx), jitter: 0.04 };
  },
};
