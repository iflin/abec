// 第 2 章：誰在研究——粒子收攏成研究者合作網路。
// 節點：發表 10 篇以上的研究者，由他的發表粒子聚成（面積＝篇數）；連線：共同發表 2 篇以上。
// 佈局（lib/layout.ts 的 networkLayout）：節點不重疊，合作篇數愈少的連線愈長。
// 每篇發表歸給作者中發表數最多的節點；不屬於任何節點的發表淡化成背景星塵。
// 研究者姓名經過第一版合併（pipeline/abec/people.py），同一人仍可能分成兩個節點。
import { AdditiveBlending, BufferAttribute, BufferGeometry, LineBasicMaterial, LineSegments, type Scene } from "three";
import type { Chapter, Ctx, LabelAnchor, Tip } from "../engine";
import { chartPointSize } from "./growth";

function area(ctx: Ctx) {
  // 橫向：網路放右側；直向：放下方
  return ctx.portrait
    ? { cx: 0, cy: -ctx.visH * 0.1, rx: ctx.visW * 0.46, ry: ctx.visH * 0.32 }
    : { cx: ctx.visW * 0.17, cy: -ctx.visH * 0.02, rx: ctx.visW * 0.3, ry: ctx.visH * 0.42 };
}
const nodePos = (ctx: Ctx, k: number): [number, number] => {
  const a = area(ctx), nd = ctx.data.net.nodes[k];
  return [a.cx + nd.x * a.rx, a.cy + nd.y * a.ry];
};
const nodeRadius = (ctx: Ctx, count: number) => {
  // 佈局時以同樣的半徑避免重疊（lib/people.ts 的 NODE_R）；x、y 方向縮放不同，取較小者，圓不會超出佈局時的範圍
  const a = area(ctx);
  return Math.min(a.rx, a.ry) * ctx.data.net.r * Math.sqrt(count / 10);
};

const ramp = (x: number, a: number, b: number) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

let lines: LineSegments | null = null;
let lineMat: LineBasicMaterial | null = null;

export const people: Chapter = {
  id: "people",
  layout(ctx) {
    const positions = new Float32Array(ctx.N * 3);
    const alpha = new Float32Array(ctx.N);
    const colors = new Float32Array(ctx.N * 3);
    const seen = new Map<number, number>();
    const counts = new Map<number, number>();
    for (let i = 0; i < ctx.N; i++) if (ctx.data.n[i] >= 0) counts.set(ctx.data.n[i], (counts.get(ctx.data.n[i]) ?? 0) + 1);
    const r = ctx.rng(13);
    const golden = Math.PI * (3 - Math.sqrt(5));
    const top = new Set(ctx.data.net.nodes.map((nd, k) => ({ k, c: nd.count })).sort((a, b) => b.c - a.c).slice(0, 12).map((o) => o.k));
    for (let i = 0; i < ctx.N; i++) {
      const k = ctx.data.n[i];
      if (k < 0) {
        positions.set([(r() * 2 - 1) * ctx.visW * 0.6, (r() * 2 - 1) * ctx.visH * 0.55, -20 - r() * 30], i * 3);
        alpha[i] = 0.14;
        colors.set([0.62, 0.79, 0.71], i * 3);
        continue;
      }
      const m = seen.get(k) ?? 0;
      seen.set(k, m + 1);
      const total = counts.get(k)!;
      const [x, y] = nodePos(ctx, k);
      const rad = nodeRadius(ctx, ctx.data.net.nodes[k].count) * Math.sqrt((m + 0.5) / total);
      const a = m * golden;
      positions.set([x + Math.cos(a) * rad, y + Math.sin(a) * rad, (r() - 0.5) * 0.4], i * 3);
      alpha[i] = 1;
      // 發表最多的 12 位用琥珀色，其他用螢光綠
      colors.set(top.has(k) ? [1.0, 0.71, 0.278] : [0.486, 0.961, 0.706], i * 3);
    }
    // 光點在 mix 0.72 就到位，剩下的捲動留給關係線浮現（見 update）
    return { positions, colors, alpha, size: chartPointSize(ctx) * 0.95, jitter: 0.03, end: 0.72 };
  },
  labels(ctx) {
    const nodes = ctx.data.net.nodes.map((nd, k) => ({ nd, k })).sort((a, b) => b.nd.count - a.nd.count)
      .slice(0, ctx.portrait ? 14 : 32);
    return nodes.map(({ nd, k }): LabelAnchor => {
      const [x, y] = nodePos(ctx, k);
      return { text: nd.name, cls: "person", at: [x, y + nodeRadius(ctx, nd.count) + 0.15, 0] };
    });
  },
  tip(i, ctx): Tip | null {
    const k = ctx.data.n[i];
    if (k < 0) return { kicker: `${ctx.data.years[ctx.data.y[i]]}`, text: ctx.data.title[i], href: "" };
    const nd = ctx.data.net.nodes[k];
    return { kicker: `${nd.name}・${nd.count} 篇・點一下看研究者頁`, text: ctx.data.title[i], href: `${ctx.assets.base}people/${nd.id}/` };
  },
  attach(scene: Scene, ctx) {
    const { edges } = ctx.data.net;
    const geo = new BufferGeometry();
    geo.setAttribute("position", new BufferAttribute(new Float32Array(edges.length * 6), 3));
    const col = new Float32Array(edges.length * 6);
    edges.forEach(([, , w], e) => {
      const v = Math.min(1, 0.25 + Math.log2(w) * 0.18);
      col.set([0.49 * v, 0.96 * v, 0.71 * v, 0.49 * v, 0.96 * v, 0.71 * v], e * 6);
    });
    geo.setAttribute("color", new BufferAttribute(col, 3));
    lineMat = new LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0, blending: AdditiveBlending, depthWrite: false });
    lines = new LineSegments(geo, lineMat);
    lines.frustumCulled = false;
    lines.visible = false;
    scene.add(lines);
    placeLines(ctx);
  },
  update(presence, _t, ctx, rel) {
    if (!lines || !lineMat) return;
    if (lines.userData.key !== `${ctx.W}x${ctx.H}`) placeLines(ctx);
    // 關係線等光點完成分布（進場 mix 0.72，見 layout 的 end）之後才浮現；離場時先淡出
    const o = (rel <= 0 ? ramp(rel + 1, 0.76, 0.96) : Math.max(0, (presence - 0.55) / 0.45)) * 0.5;
    lineMat.opacity = o;
    lines.visible = o > 0.01;
  },
};

function placeLines(ctx: Ctx) {
  if (!lines) return;
  const pos = lines.geometry.getAttribute("position") as BufferAttribute;
  ctx.data.net.edges.forEach(([a, b], e) => {
    const [ax, ay] = nodePos(ctx, a), [bx, by] = nodePos(ctx, b);
    (pos.array as Float32Array).set([ax, ay, -0.2, bx, by, -0.2], e * 6);
  });
  pos.needsUpdate = true;
  lines.userData.key = `${ctx.W}x${ctx.H}`;
}
