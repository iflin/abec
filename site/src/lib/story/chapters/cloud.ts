// 第 0 章：開場——每一篇發表都是夜林霧氣中的一顆光點。
import type { Chapter } from "../engine";
import { chartPointSize } from "./growth";

export const cloud: Chapter = {
  id: "cloud",
  layout(ctx) {
    const r = ctx.rng(42);
    const positions = new Float32Array(ctx.N * 3);
    for (let i = 0; i < ctx.N; i++) {
      positions[i * 3] = (r() * 2 - 1) * ctx.visW * 0.75;
      positions[i * 3 + 1] = (r() * 2 - 1) * ctx.visH * 0.7;
      positions[i * 3 + 2] = -r() * 60 + 8;
    }
    // 雲的階段粒子較大、晃動較明顯
    return { positions, size: chartPointSize(ctx) * 2.4, jitter: 1.2 };
  },
};
