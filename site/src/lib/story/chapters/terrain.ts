// 第 2 章：走遍臺灣——粒子依年份降落到 3D 臺灣地形上，在各屆舉辦地點堆成光柱。
//
// 地形：內政部 20m DEM 降採樣的高度網格（public/story/terrain-height.bin.gz）與山影／等高線貼圖
// （terrain-tex.webp：R 山影、G 等高線、B 高度、A 陸地），由 pipeline/tools/build_terrain.py 產生。
// 座標：地形放在 XZ 平面，北方朝 -Z；鏡頭從南方上空斜看。
import {
  BufferAttribute, BufferGeometry, Color, Mesh, ShaderMaterial, TextureLoader, Vector3, type Scene, type Texture,
} from "three";
import type { Chapter, Ctx, LabelAnchor, Tip } from "../engine";
import { chartPointSize } from "./growth";

export type TerrainMeta = {
  mesh: { w: number; h: number };
  widthMeters: number;
  heightMeters: number;
  maxElevation: number;
  venues: { year: number; site: string; city: string; u: number; v: number }[];
};
export type TerrainAssets = { meta: TerrainMeta; heights: Uint16Array; base: string; confBase: string };

const LENGTH = 40; // 臺灣南北長度（世界單位）
const EXAG = 4; // 垂直誇張
const PILLAR_COLS = 3; // 光柱截面 3×3 顆

// 自訂著色器不做色彩空間轉換，所以顏色直接用 0–1 的 sRGB 值（不經過 Color 的自動線性轉換）
const raw = (hex: string) => {
  const n = parseInt(hex.slice(1), 16);
  return new Color().setRGB(((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255, "");
};
const vec = (hex: string) => { const c = raw(hex); return new Vector3(c.r, c.g, c.b); };
const SUNSET = raw("#E8743B");
const EMBER = raw("#8a3a1e");
const GLOW = raw("#FFB547");

function dims(meta: TerrainMeta) {
  const L = LENGTH;
  const W = (L * meta.widthMeters) / meta.heightMeters;
  const unitPerMeter = L / meta.heightMeters;
  return { L, W, yScale: unitPerMeter * EXAG };
}

/** 網格座標 (u: 西→東, v: 北→南) 轉成世界座標與地表高度。網格外（例如澎湖）立在海面上的實際位置。 */
function toWorld(a: TerrainAssets, u: number, v: number): [number, number, number] {
  const { L, W, yScale } = dims(a.meta);
  if (u < 0 || u > 1 || v < 0 || v > 1) return [(u - 0.5) * W, 0, (v - 0.5) * L];
  const { w, h } = a.meta.mesh;
  const x = Math.min(w - 1, Math.max(0, u * (w - 1)));
  const y = Math.min(h - 1, Math.max(0, v * (h - 1)));
  const x0 = Math.floor(x), y0 = Math.floor(y), x1 = Math.min(w - 1, x0 + 1), y1 = Math.min(h - 1, y0 + 1);
  const fx = x - x0, fy = y - y0;
  const H = (xx: number, yy: number) => a.heights[yy * w + xx];
  const z = (H(x0, y0) * (1 - fx) + H(x1, y0) * fx) * (1 - fy) + (H(x0, y1) * (1 - fx) + H(x1, y1) * fx) * fy;
  return [(u - 0.5) * W, z * yScale, (v - 0.5) * L];
}

const vert = /* glsl */ `
  varying vec2 vUv;
  varying float vH;
  void main() {
    vUv = uv;
    vH = position.y;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;
const frag = /* glsl */ `
  uniform sampler2D uTex;
  uniform float uOpacity;
  uniform vec3 uLow;
  uniform vec3 uHigh;
  uniform vec3 uRidge;
  varying vec2 vUv;
  varying float vH;
  void main() {
    vec4 t = texture2D(uTex, vUv);
    if (t.a < 0.5) discard;                          // 海
    float shade = t.r;                               // 山影
    vec3 base = mix(uLow, uHigh, smoothstep(0.0, 0.7, t.b));
    vec3 col = base * (0.4 + shade * 0.62);
    float coast = step(0.8, t.g);                    // 海岸線（G=1）
    float contour = t.g * (1.0 - coast);             // 等高線（G≈0.55）
    col += uRidge * (coast * 0.85 + contour * 0.12);
    gl_FragColor = vec4(col, uOpacity);
  }
`;

/** 高度網格以 gzip 存放（150 KB → 約 55 KB；.bin 不會被 Cloudflare 自動壓縮）。
 *  若伺服器已自動解壓（沒有 gzip 檔頭 1f 8b）就直接使用。 */
async function gunzip(buf: ArrayBuffer): Promise<ArrayBuffer> {
  const b = new Uint8Array(buf, 0, 2);
  if (b[0] !== 0x1f || b[1] !== 0x8b) return buf;
  return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}

/** 預先載入地形資料（在 Story.astro 中呼叫）。 */
export async function loadTerrain(base: string, confBase: string): Promise<TerrainAssets> {
  const [meta, buf] = await Promise.all([
    fetch(`${base}story/terrain.json`).then((r) => r.json()),
    fetch(`${base}story/terrain-height.bin.gz`).then((r) => r.arrayBuffer()).then(gunzip),
  ]);
  return { meta, heights: new Uint16Array(buf), base, confBase };
}

type Plan = {
  venueOfYear: Map<number, { site: string; city: string; x: number; y: number; z: number }>;
  counts: Map<number, number>;
};
const plans = new WeakMap<Ctx, Plan>();

function plan(ctx: Ctx, a: TerrainAssets): Plan {
  const hit = plans.get(ctx);
  if (hit) return hit;
  // 同一地點多次舉辦時，各屆光柱沿小圓圈錯開
  const bySite = new Map<string, number[]>();
  for (const v of a.meta.venues) {
    const k = `${v.u.toFixed(3)},${v.v.toFixed(3)}`;
    bySite.set(k, [...(bySite.get(k) ?? []), v.year]);
  }
  const venueOfYear: Plan["venueOfYear"] = new Map();
  for (const v of a.meta.venues) {
    const k = `${v.u.toFixed(3)},${v.v.toFixed(3)}`;
    const yrs = bySite.get(k)!.sort();
    const idx = yrs.indexOf(v.year);
    const n = yrs.length;
    const [x, y, z] = toWorld(a, v.u, v.v);
    const r = n > 1 ? 0.55 : 0;
    const ang = (idx / n) * Math.PI * 2;
    venueOfYear.set(v.year, { site: v.site, city: v.city, x: x + Math.cos(ang) * r, y, z: z + Math.sin(ang) * r });
  }
  const counts = new Map<number, number>();
  for (let i = 0; i < ctx.N; i++) {
    const y = ctx.data.years[ctx.data.y[i]];
    counts.set(y, (counts.get(y) ?? 0) + 1);
  }
  const p = { venueOfYear, counts };
  plans.set(ctx, p);
  return p;
}

let material: ShaderMaterial | null = null;
let texUrl = "";
let texRequested = false;
let mesh: Mesh | null = null;

export const terrain: Chapter = {
  id: "terrain",

  layout(ctx) {
    const a = ctx.assets.terrain as TerrainAssets;
    const { venueOfYear, counts } = plan(ctx, a);
    const { L } = dims(a.meta);
    const N = ctx.N;
    const positions = new Float32Array(N * 3);
    const colors = new Float32Array(N * 3);
    const alpha = new Float32Array(N);
    const delay = new Float32Array(N);
    const years = ctx.data.years;
    const y0 = years[0], y1 = years[years.length - 1];
    const step = 0.085; // 光柱中粒子的間距
    const stack = new Map<number, number>();
    const r = ctx.rng(2);
    const c = new Color();
    for (let i = 0; i < N; i++) {
      const year = years[ctx.data.y[i]];
      const t = (year - y0) / (y1 - y0);
      const v = venueOfYear.get(year);
      if (v) {
        const k = stack.get(year) ?? 0;
        stack.set(year, k + 1);
        const layer = Math.floor(k / (PILLAR_COLS * PILLAR_COLS));
        const cell = k % (PILLAR_COLS * PILLAR_COLS);
        const cx = (cell % PILLAR_COLS) - (PILLAR_COLS - 1) / 2, cz = Math.floor(cell / PILLAR_COLS) - (PILLAR_COLS - 1) / 2;
        positions.set([v.x + cx * step, v.y + 0.12 + layer * step, v.z + cz * step], i * 3);
        c.copy(EMBER).lerp(SUNSET, 0.35 + 0.65 * t);
        if (k >= (counts.get(year) ?? 0) - PILLAR_COLS * PILLAR_COLS) c.lerp(GLOW, 0.55); // 柱頂較亮
        alpha[i] = 1;
      } else {
        // 舉辦地點待確認的屆次（2021）：在島嶼東方海面上空化成淡淡的光塵
        positions.set([(0.55 + r() * 0.12) * L * 0.5 + 4, 3 + r() * 3, (r() - 0.5) * 6], i * 3);
        c.copy(raw("#9FC9B6"));
        alpha[i] = 0.25;
      }
      colors.set([c.r, c.g, c.b], i * 3);
      // 依年份先後落下
      delay[i] = Math.min(1, t * 0.95 + ctx.seed[i] * 0.05);
    }
    return { positions, colors, alpha, delay, size: Math.max(2.2, chartPointSize(ctx) * 0.9), jitter: 0.015, blend: "normal" };
  },

  camera(ctx) {
    // 橫向：島嶼放在畫面右側（左側是文字），鏡頭從南方上空約 50° 俯看
    return ctx.portrait
      ? { pos: [0, 66, 26], target: [0, 0, -7] }
      : { pos: [-9, 30, 27], target: [-9, 0, 0] };
  },

  labels(ctx) {
    const a = ctx.assets.terrain as TerrainAssets;
    const { venueOfYear, counts } = plan(ctx, a);
    // 只標示代表性的地點：第一屆、最新一屆、舉辦兩次以上的地點
    const bySite = new Map<string, number[]>();
    for (const [y, v] of venueOfYear) bySite.set(v.site, [...(bySite.get(v.site) ?? []), y]);
    const out: LabelAnchor[] = [];
    // 依舉辦次數排序，重疊時保留次數多的
    for (const [site, yrs] of [...bySite].sort((a, b) => b[1].length - a[1].length)) {
      const first = Math.min(...yrs), last = Math.max(...yrs);
      const keep = yrs.length > 1 || first === 1986 || last === Math.max(...venueOfYear.keys());
      if (!keep) continue;
      const v = venueOfYear.get(last)!;
      const top = v.y + 0.12 + Math.ceil((counts.get(last) ?? 0) / 9) * 0.085 + 0.3;
      const name = site.length > 8 ? site.slice(0, 8) + "⋯" : site;
      out.push({ text: `${name}\n${yrs.sort().join("、")}`, cls: "venue", at: [v.x, top, v.z] });
    }
    return out;
  },

  tip(i, ctx): Tip | null {
    const a = ctx.assets.terrain as TerrainAssets;
    const { venueOfYear, counts } = plan(ctx, a);
    const year = ctx.data.years[ctx.data.y[i]];
    const v = venueOfYear.get(year);
    if (!v) return { kicker: `${year}・舉辦地點待確認`, text: `${counts.get(year)} 篇發表`, href: `${a.confBase}${year}/` };
    return { kicker: `${year}・${v.city}`, text: `${v.site}・${counts.get(year)} 篇發表`, href: `${a.confBase}${year}/` };
  },

  attach(scene: Scene, ctx) {
    const a = ctx.assets.terrain as TerrainAssets;
    const { L, W, yScale } = dims(a.meta);
    const { w, h } = a.meta.mesh;
    const pos = new Float32Array(w * h * 3);
    const uv = new Float32Array(w * h * 2);
    for (let j = 0; j < h; j++) {
      for (let i = 0; i < w; i++) {
        const k = j * w + i;
        pos.set([(i / (w - 1) - 0.5) * W, a.heights[k] * yScale, (j / (h - 1) - 0.5) * L], k * 3);
        uv.set([i / (w - 1), 1 - j / (h - 1)], k * 2);
      }
    }
    const idx = new Uint32Array((w - 1) * (h - 1) * 6);
    let n = 0;
    for (let j = 0; j < h - 1; j++) {
      for (let i = 0; i < w - 1; i++) {
        const k = j * w + i;
        idx.set([k, k + w, k + 1, k + 1, k + w, k + w + 1], n);
        n += 6;
      }
    }
    const geo = new BufferGeometry();
    geo.setAttribute("position", new BufferAttribute(pos, 3));
    geo.setAttribute("uv", new BufferAttribute(uv, 2));
    geo.setIndex(new BufferAttribute(idx, 1));
    material = new ShaderMaterial({
      vertexShader: vert, fragmentShader: frag, transparent: true, depthWrite: true,
      uniforms: {
        uTex: { value: null as Texture | null }, uOpacity: { value: 0 },
        uLow: { value: vec("#163a30") }, uHigh: { value: vec("#55856d") },
        uRidge: { value: vec("#7CF5B4") },
      },
    });
    texUrl = `${a.base}story/terrain-tex.webp`; // 貼圖（約 570 KB）等接近本章時才載入
    mesh = new Mesh(geo, material);
    mesh.visible = false;
    mesh.renderOrder = 1;
    scene.add(mesh);
  },

  update(presence, _t, ctx) {
    if (!material || !mesh) return;
    if (presence > 0 && !texRequested) {
      texRequested = true;
      new TextureLoader().load(texUrl, (tex) => {
        tex.flipY = true;
        material!.uniforms.uTex.value = tex;
        ctx.assets.wake?.(); // 動畫閒置停止時，貼圖載入後要再畫一次
      });
    }
    const o = Math.min(1, presence * 1.6);
    material.uniforms.uOpacity.value = o;
    mesh.visible = o > 0.01 && material.uniforms.uTex.value !== null;
  },
};
