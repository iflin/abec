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

/**
 * 合作網路佈局（首頁第 3 章）：節點有大小，連線長短反映合作篇數。
 * - 連線：理想長度 = 兩節點半徑和 + 間距；間距隨合作篇數變短（2 篇的弱關係明顯比 9 篇的遠）
 * - 碰撞：節點的圓（radius，正規化座標）互不重疊，另留 pad 空隙
 * - 斥力：讓沒有直接連線的節點彼此推開；向中心的弱引力讓整體收在 [-1, 1] 內
 * 先讓連線與斥力排出結構，後段才加入碰撞（一開始就碰撞會把節點卡成均勻的圓盤，看不出群聚）。
 * 最後把位置與半徑一起等比放大到填滿 [-1, 1]（等比縮放不會產生重疊）；回傳的 scale 要乘在半徑上。
 */
export function networkLayout(
  n: number,
  edges: Edge[],
  radius: number[],
  opts: { iterations?: number; pad?: number; gap?: number; charge?: number; gravity?: number; link?: number; collideFrom?: number; seed?: number } = {},
): { x: number[]; y: number[]; scale: number } {
  const { iterations = 700, pad = 0.006, gap = 0.1, charge = 0.00015, gravity = 0.12, link = 3, collideFrom = 0.6, seed: s0 = 7 } = opts;
  let seed = s0;
  const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const x = new Float64Array(n), y = new Float64Array(n), vx = new Float64Array(n), vy = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const a = rand() * Math.PI * 2, r = Math.sqrt(rand()) * 0.9;
    x[i] = Math.cos(a) * r; y[i] = Math.sin(a) * r;
  }
  const deg = new Float64Array(n);
  for (const [i, j] of edges) { deg[i]++; deg[j]++; }
  const links = edges.map(([i, j, w]) => ({
    i, j,
    len: radius[i] + radius[j] + pad + gap / Math.pow(Math.log2(1 + w), 1.5),
    str: Math.min(1, link / Math.min(deg[i], deg[j])),
    bias: deg[i] / (deg[i] + deg[j]),
  }));
  // n 約 300，直接兩兩配對
  const eachPair = (fn: (i: number, j: number) => void) => {
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) fn(i, j);
  };
  let alpha = 1;
  const decay = 1 - Math.pow(0.001, 1 / iterations);
  for (let it = 0; it < iterations; it++) {
    alpha += (0 - alpha) * decay;
    // 連線（彈簧趨向理想長度）
    for (const l of links) {
      let dx = x[l.j] + vx[l.j] - x[l.i] - vx[l.i], dy = y[l.j] + vy[l.j] - y[l.i] - vy[l.i];
      const d = Math.hypot(dx, dy) || 1e-6;
      const f = ((d - l.len) / d) * alpha * l.str;
      dx *= f; dy *= f;
      vx[l.j] -= dx * l.bias; vy[l.j] -= dy * l.bias;
      vx[l.i] += dx * (1 - l.bias); vy[l.i] += dy * (1 - l.bias);
    }
    // 斥力
    eachPair((i, j) => {
      const dx = x[j] - x[i], dy = y[j] - y[i];
      const d2 = Math.max(dx * dx + dy * dy, 1e-4);
      const f = (charge * alpha) / d2;
      vx[i] -= dx * f; vy[i] -= dy * f; vx[j] += dx * f; vy[j] += dy * f;
    });
    // 向中心的弱引力
    for (let i = 0; i < n; i++) { vx[i] -= x[i] * gravity * alpha; vy[i] -= y[i] * gravity * alpha; }
    // 更新位置（速度衰減）
    for (let i = 0; i < n; i++) {
      vx[i] *= 0.6; vy[i] *= 0.6;
      x[i] += vx[i]; y[i] += vy[i];
    }
    // 碰撞：重疊的圓依面積比例推開；最後幾輪多解幾次，確保收斂後不重疊
    const passes = it < iterations * collideFrom ? 0 : it > iterations - 60 ? 4 : 1;
    for (let p = 0; p < passes; p++) {
      eachPair((i, j) => {
        const dx = x[j] - x[i], dy = y[j] - y[i], min = radius[i] + radius[j] + pad;
        const d2 = dx * dx + dy * dy;
        if (d2 >= min * min) return;
        const d = Math.sqrt(d2) || 1e-6, push = (min - d) / d * 0.5;
        const ri = radius[i] ** 2, rj = radius[j] ** 2, wi = rj / (ri + rj), wj = ri / (ri + rj);
        x[i] -= dx * push * wi * 2; y[i] -= dy * push * wi * 2;
        x[j] += dx * push * wj * 2; y[j] += dy * push * wj * 2;
      });
      // 邊界：整顆圓留在 [-1, 1] 內
      for (let i = 0; i < n; i++) {
        const lim = 1 - radius[i];
        x[i] = Math.max(-lim, Math.min(lim, x[i])); y[i] = Math.max(-lim, Math.min(lim, y[i]));
      }
    }
  }
  separate(x, y, radius, pad); // 收尾：模擬結束仍有少數重疊時推開
  let ext = 0;
  for (let i = 0; i < n; i++) ext = Math.max(ext, Math.abs(x[i]) + radius[i], Math.abs(y[i]) + radius[i]);
  const scale = 1 / (ext || 1);
  return { x: [...x].map((v) => +(v * scale).toFixed(4)), y: [...y].map((v) => +(v * scale).toFixed(4)), scale };
}

/**
 * 把重疊的圓推開（只做碰撞，不改變整體結構）：互動合作關係圖在 forceLayout 之後使用。
 * 以網格分桶找鄰近節點；位置原地修改。
 */
export function separate(x: number[] | Float64Array, y: number[] | Float64Array, radius: number[], pad = 0.001, maxPasses = 2000) {
  const n = x.length;
  const cell = Math.max(...radius) * 2 + pad;
  const key = (gx: number, gy: number) => (gx + 5000) * 20000 + (gy + 5000);
  for (let p = 0; p < maxPasses; p++) {
    const grid = new Map<number, number[]>();
    for (let i = 0; i < n; i++) {
      const k = key(Math.floor(x[i] / cell), Math.floor(y[i] / cell));
      const b = grid.get(k);
      if (b) b.push(i); else grid.set(k, [i]);
    }
    let moved = false;
    for (const [k, list] of grid) {
      const gx = Math.floor(k / 20000) - 5000, gy = (k % 20000) - 5000;
      for (let ox = 0; ox <= 1; ox++) for (let oy = -1; oy <= 1; oy++) {
        if (ox === 0 && oy < 0) continue;
        const other = ox === 0 && oy === 0 ? list : grid.get(key(gx + ox, gy + oy));
        if (!other) continue;
        for (let a = 0; a < list.length; a++) for (let b = other === list ? a + 1 : 0; b < other.length; b++) {
          const i = list[a], j = other[b];
          const dx = x[j] - x[i], dy = y[j] - y[i], min = radius[i] + radius[j] + pad * 0.5;
          const d2 = dx * dx + dy * dy;
          if (d2 >= min * min) continue;
          moved = true;
          const d = Math.sqrt(d2) || 1e-6, push = ((radius[i] + radius[j] + pad - d) / d) * 0.5;
          const ri = radius[i] ** 2, rj = radius[j] ** 2, wi = rj / (ri + rj), wj = ri / (ri + rj);
          x[i] -= dx * push * wi * 2; y[i] -= dy * push * wi * 2;
          x[j] += dx * push * wj * 2; y[j] += dy * push * wj * 2;
        }
      }
    }
    if (!moved) break;
  }
}
