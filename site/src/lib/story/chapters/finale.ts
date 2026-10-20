// 第 6 章：進入資料庫——粒子收束成畫面中央搜尋框的光框。
import type { Chapter } from "../engine";
import { chartPointSize } from "./growth";

export const finale: Chapter = {
  id: "finale",
  layout(ctx) {
    const r = ctx.rng(7);
    // 尺寸對齊畫面中央的搜尋框（寬 min(560px, 畫面寬 − 32px)、高 60px）
    const unitPx = ctx.H / ctx.visH;
    const bw = Math.min(560, ctx.W - 32) / unitPx + 0.8, bh = 60 / unitPx + 0.8;
    const per = 2 * (bw + bh);
    const positions = new Float32Array(ctx.N * 3);
    for (let i = 0; i < ctx.N; i++) {
      let d = ((i * 0.618034) % 1) * per;
      let x: number, y: number;
      if (d < bw) { x = -bw / 2 + d; y = bh / 2; }
      else if ((d -= bw) < bh) { x = bw / 2; y = bh / 2 - d; }
      else if ((d -= bh) < bw) { x = bw / 2 - d; y = -bh / 2; }
      else { d -= bw; x = -bw / 2; y = -bh / 2 + d; }
      positions[i * 3] = x + (r() - 0.5) * 0.35;
      positions[i * 3 + 1] = y + (r() - 0.5) * 0.35;
      positions[i * 3 + 2] = (r() - 0.5) * 0.4;
    }
    return { positions, size: chartPointSize(ctx), jitter: 0.04 };
  },
};
