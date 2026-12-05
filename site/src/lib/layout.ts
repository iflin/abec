// 力導向佈局（Fruchterman–Reingold）：研究者網路、機構網路、互動合作關係圖共用。只在建置時執行。
// 固定亂數種子，每次建置結果相同。節點多時以網格分桶近似斥力，避免 O(n²)。

export type Edge = [number, number, number]; // [i, j, 權重]

export function forceLayout(
  n: number,
  edges: Edge[],
  opts: { iterations?: number; gravity?: number; spread?: number; seed?: number } = {},
): { x: number[]; y: number[] } {
  const { iterations = 500, gravity = 0.6, spread = 0.65, seed: s0 = 7 } = opts;
  let seed = s0;
  const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const x = new Float64Array(n).map(() => rand() * 2 - 1);
  const y = new Float64Array(n).map(() => rand() * 2 - 1);
  const k = Math.sqrt(4 / n);
  const cutoff = k * 6; // 超過這個距離的斥力忽略（網格分桶）
  let temp = 0.2;
  const big = n > 600;
  for (let it = 0; it < iterations; it++) {
    const dx = new Float64Array(n), dy = new Float64Array(n);
    const repel = (i: number, j: number) => {
      const ddx = x[i] - x[j], ddy = y[i] - y[j];
      const d2 = ddx * ddx + ddy * ddy + 1e-6;
      if (big && d2 > cutoff * cutoff) return;
      const f = (k * k) / d2;
      dx[i] += ddx * f; dy[i] += ddy * f; dx[j] -= ddx * f; dy[j] -= ddy * f;
    };
    if (!big) {
      for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) repel(i, j);
    } else {
      const grid = new Map<string, number[]>();
      const key = (gx: number, gy: number) => `${gx},${gy}`;
      for (let i = 0; i < n; i++) {
        const gk = key(Math.floor(x[i] / cutoff), Math.floor(y[i] / cutoff));
        const b = grid.get(gk);
        if (b) b.push(i); else grid.set(gk, [i]);
      }
      for (const [gk, list] of grid) {
        const [gx, gy] = gk.split(",").map(Number);
        for (let ox = 0; ox <= 1; ox++) for (let oy = -1; oy <= 1; oy++) {
          if (ox === 0 && oy < 0) continue;
          const other = ox === 0 && oy === 0 ? list : grid.get(key(gx + ox, gy + oy));
          if (!other) continue;
          for (let a = 0; a < list.length; a++) {
            for (let b = other === list ? a + 1 : 0; b < other.length; b++) repel(list[a], other[b]);
          }
        }
      }
    }
    for (const [i, j, w] of edges) {
      const ddx = x[i] - x[j], ddy = y[i] - y[j];
      const d = Math.sqrt(ddx * ddx + ddy * ddy) + 1e-6;
      const f = (d * Math.log2(1 + w)) / k;
      dx[i] -= (ddx / d) * f; dy[i] -= (ddy / d) * f; dx[j] += (ddx / d) * f; dy[j] += (ddy / d) * f;
    }
    for (let i = 0; i < n; i++) {
      dx[i] -= x[i] * gravity; dy[i] -= y[i] * gravity; // 向中心的弱引力，避免孤立節點飄走
      const d = Math.sqrt(dx[i] * dx[i] + dy[i] * dy[i]) + 1e-9;
      x[i] += (dx[i] / d) * Math.min(d, temp);
      y[i] += (dy[i] / d) * Math.min(d, temp);
    }
    temp *= 0.992;
  }
  // 中心區通常很擁擠：以 r^spread 的徑向轉換把中心展開、外圈收近，再正規化到 [-1, 1]
  for (let i = 0; i < n; i++) {
    const r = Math.hypot(x[i], y[i]) + 1e-9, r2 = Math.pow(r, spread);
    x[i] *= r2 / r; y[i] *= r2 / r;
  }
  const m = Math.max(...x.map(Math.abs), ...y.map(Math.abs)) || 1;
  return { x: [...x].map((v) => +(v / m).toFixed(4)), y: [...y].map((v) => +(v / m).toFixed(4)) };
}
