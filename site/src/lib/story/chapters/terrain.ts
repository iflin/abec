// 第 6 章：走遍臺灣——粒子依年份降落到 3D 臺灣地形上，每個舉辦過的縣市聚成一圈「年輪」：
// 每舉辦一屆就多長一圈（由內而外、由早到晚），面積代表發表篇數。光圈依實際位置擺放，
// 彼此重疊時稍微推開（Dorling 圖），臺北、臺中這些常辦的城市才不會疊成一團。
// 橫向畫面把臺灣「打橫」：鏡頭從臺灣海峽上空往東看，北在左、南（墾丁）在右，整座島放得進畫面。
//
// 地形：內政部 20m DEM 降取樣的高度網格（public/story/terrain-height.bin.gz）與山影／等高線貼圖
// （terrain-tex.webp：R 山影、G 等高線、B 高度、A 陸地），由 pipeline/tools/build_terrain.py 產生。
// 座標：地形放在 XZ 平面，北方朝 -Z，從西方（直向畫面是南方）上空斜看。
// 鏡頭不動：各章共用同一個鏡頭，這一章改把整個臺灣（地形、光點、標籤）轉到「從斜看的角度看到的樣子」
// 擺在鏡頭前（見 view()）。進出這一章時鏡頭不必轉動，柱狀圖與臺灣都不會跟著翻轉。
import {
  BufferAttribute, BufferGeometry, Color, Matrix4, Mesh, PerspectiveCamera, ShaderMaterial, TextureLoader, Vector3,
  type Scene, type Texture,
} from "three";
import { DEFAULT_POSE, FOV, type CameraPose, type Chapter, type Ctx, type LabelAnchor, type Layout, type Tip } from "../engine";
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
const RING_MAX = 2.3; // 最大光圈（臺北）的半徑（世界單位）
const RING_GAP = 0.35; // 光圈之間至少留的距離
const ELEVATION = (54 * Math.PI) / 180; // 橫向畫面的鏡頭仰角

// 進出場轉場（2026-12 定案）：
//   進場：柱狀圖的光點先沿海岸線與等高線畫出平面的臺灣（海岸先、山頂後），接著山脈從平地升起、光點同時收攏成年輪。
//   離場：地形先褪成只剩海岸線與等高線的線稿，再沉入海面（從海岸往山頂淹沒）；年輪的光點直接飛到下一章的分布。
const CONTOUR_STEP = 500; // 與地形貼圖的等高線間距相同（pipeline/tools/build_terrain.py）
let SINK_DEPTH = 2; // 沉沒時往下移的距離（世界單位），在 attach 依最高峰設定
const ramp = (x: number, a: number, b: number) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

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

// 地形著色器的轉場參數（預設值＝完整的地形）：
//   uLift 山脈高度 0（平的）→1；uFill 填色 0（透明）→1；uLine 0→1 褪成只剩海岸線與等高線的線稿；
//   uSink 往下沉的距離；uSea 1＝海面（地形座標 y=0）以下的部分不畫，往下沉時看起來就是從海岸往山頂被海淹沒。
const vert = /* glsl */ `
  uniform float uLift;
  uniform float uSink;
  varying vec2 vUv;
  varying float vY;
  void main() {
    vUv = uv;
    vec3 p = position;
    p.y = p.y * uLift - uSink;
    vY = p.y;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }
`;
const frag = /* glsl */ `
  uniform sampler2D uTex;
  uniform float uOpacity;
  uniform float uFill;
  uniform float uSea;
  uniform float uLine;
  uniform vec3 uLineCol;
  uniform vec3 uLow;
  uniform vec3 uHigh;
  uniform vec3 uRidge;
  varying vec2 vUv;
  varying float vY;
  void main() {
    vec4 t = texture2D(uTex, vUv);
    if (t.a < 0.5) discard;                          // 海
    if (uSea > 0.5 && vY < 0.0) discard;             // 沉到海面下
    float shade = t.r;                               // 山影
    vec3 base = mix(uLow, uHigh, smoothstep(0.0, 0.7, t.b));
    vec3 col = base * (0.4 + shade * 0.62);
    float coast = step(0.8, t.g);                    // 海岸線（G=1）
    float contour = t.g * (1.0 - coast);             // 等高線（G≈0.55）
    col += uRidge * (coast * 0.85 + contour * 0.12);
    // 線稿：遠看時貼圖縮小、細線變淡，所以用寬一點的門檻抓線
    float coastM = smoothstep(0.6, 0.85, t.g);
    float lines = max(coastM, smoothstep(0.06, 0.3, t.g) * (1.0 - coastM) * 0.75);
    col = mix(col, uLineCol, uLine);
    float a = uFill * uOpacity * mix(1.0, lines, uLine);
    if (a < 0.01) discard;                           // 透明的部分不寫入深度，不會擋住光點
    gl_FragColor = vec4(col, a);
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

type City = { city: string; x: number; y: number; z: number; r: number; years: number[]; sites: string[]; n: number };
type Plan = {
  cities: City[];
  cityOfYear: Map<number, City>;
  siteOfYear: Map<number, string>;
  counts: Map<number, number>;
};
const plans = new WeakMap<Ctx, Plan>();

function plan(ctx: Ctx, a: TerrainAssets): Plan {
  const hit = plans.get(ctx);
  if (hit) return hit;
  const counts = new Map<number, number>();
  for (let i = 0; i < ctx.N; i++) {
    const y = ctx.data.years[ctx.data.y[i]];
    counts.set(y, (counts.get(y) ?? 0) + 1);
  }
  // 依縣市彙整：位置取各屆地點的平均，篇數加總
  const by = new Map<string, { u: number; v: number; years: number[]; sites: string[]; n: number }>();
  const siteOfYear = new Map<number, string>();
  for (const v of a.meta.venues) {
    const c = by.get(v.city) ?? { u: 0, v: 0, years: [], sites: [], n: 0 };
    c.u += v.u; c.v += v.v; c.years.push(v.year); c.n += counts.get(v.year) ?? 0;
    if (!c.sites.includes(v.site)) c.sites.push(v.site);
    by.set(v.city, c);
    siteOfYear.set(v.year, v.site);
  }
  const { L, W } = dims(a.meta);
  const nMax = Math.max(...[...by.values()].map((c) => c.n));
  const cities: City[] = [...by].map(([city, c]) => {
    const [x, , z] = toWorld(a, c.u / c.years.length, c.v / c.years.length);
    return { city, x, y: 0, z, r: RING_MAX * Math.sqrt(c.n / nMax), years: c.years.sort((p, q) => p - q), sites: c.sites, n: c.n };
  });
  // Dorling：重疊的光圈互相推開，同時被拉回原本的位置
  const home = cities.map((c) => [c.x, c.z]);
  for (let it = 0; it < 300; it++) {
    for (let i = 0; i < cities.length; i++) {
      for (let j = i + 1; j < cities.length; j++) {
        const A = cities[i], B = cities[j];
        let dx = B.x - A.x, dz = B.z - A.z;
        const d = Math.hypot(dx, dz) || 1e-3;
        const over = A.r + B.r + RING_GAP - d;
        if (over <= 0) continue;
        dx /= d; dz /= d;
        const wa = B.r ** 2 / (A.r ** 2 + B.r ** 2), wb = 1 - wa; // 小的光圈讓位多一點
        A.x -= dx * over * wa * 0.5; A.z -= dz * over * wa * 0.5;
        B.x += dx * over * wb * 0.5; B.z += dz * over * wb * 0.5;
      }
    }
    cities.forEach((c, i) => { c.x += (home[i][0] - c.x) * 0.02; c.z += (home[i][1] - c.z) * 0.02; });
  }
  // 光圈浮在圈內最高的地表上方（山區的地點不會被山頭穿過）
  for (const c of cities) {
    let top = 0;
    for (let k = 0; k < 40; k++) {
      const ang = k * 2.39996, rr = c.r * Math.sqrt((k + 0.5) / 40);
      const px = c.x + Math.cos(ang) * rr, pz = c.z + Math.sin(ang) * rr;
      top = Math.max(top, toWorld(a, px / W + 0.5, pz / L + 0.5)[1]);
    }
    c.y = top + 0.12;
  }
  const cityOfYear = new Map<number, City>();
  for (const c of cities) for (const y of c.years) cityOfYear.set(y, c);
  const p = { cities, cityOfYear, siteOfYear, counts };
  plans.set(ctx, p);
  return p;
}

/** 沿海岸線與等高線（平地上，高度 0）取 N 個點，給「光點畫等高線」用。
 *  回傳每顆粒子的位置與畫出的先後（海岸線先、山頂最後；同一條線由北往南），
 *  粒子依目的地（年輪）的南北位置對應，之後收攏成年輪時移動距離最短。 */
function contourPoints(ctx: Ctx, a: TerrainAssets, dest: Float32Array): { pos: Float32Array; order: Float32Array } {
  const { w, h } = a.meta.mesh;
  const { L, W } = dims(a.meta);
  const H = a.heights;
  const levels = [0.5];
  // 光點只畫每隔一條（1000 公尺）：山區的 500 公尺等高線太密，光點會糊成一片；之間的線由地形貼圖補上
  for (let z = CONTOUR_STEP * 2; z < a.meta.maxElevation; z += CONTOUR_STEP * 2) levels.push(z);
  const cand: { x: number; z: number; lv: number }[] = [];
  const cross = (k1: number, k2: number, i: number, j: number, di: number, dj: number) => {
    const h1 = H[k1], h2 = H[k2];
    levels.forEach((lv, li) => {
      if ((h1 - lv) * (h2 - lv) >= 0) return;
      const t = (lv - h1) / (h2 - h1);
      cand.push({ x: ((i + di * t) / (w - 1) - 0.5) * W, z: ((j + dj * t) / (h - 1) - 0.5) * L, lv: li });
    });
  };
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
    const k = j * w + i;
    if (i < w - 1) cross(k, k + 1, i, j, 1, 0);
    if (j < h - 1) cross(k, k + w, i, j, 0, 1);
  }
  // 依「線、由北往南」排序，平均取 N 個點（點不夠時同一點附近放好幾顆）
  cand.sort((p, q) => p.lv - q.lv || p.z - q.z);
  const C = cand.length, N = ctx.N, r = ctx.rng(13);
  const pick = Array.from({ length: N }, (_, k) => {
    const c = cand[Math.min(C - 1, Math.floor(((k + r() * 0.999) * C) / N))];
    return { x: c.x + (r() - 0.5) * 0.03, z: c.z + (r() - 0.5) * 0.03, o: k / (N - 1) };
  });
  pick.sort((p, q) => p.z - q.z);
  const byDest = [...Array(N).keys()].sort((p, q) => dest[p * 3 + 2] - dest[q * 3 + 2]);
  const pos = new Float32Array(N * 3), order = new Float32Array(N);
  byDest.forEach((i, k) => { pos.set([pick[k].x, 0.05, pick[k].z], i * 3); order[i] = pick[k].o; });
  return { pos, order };
}

/** 斜看臺灣的鏡頭姿勢（地形座標）。 */
function pose(ctx: Ctx): CameraPose {
  const tv = Math.tan((FOV * Math.PI) / 360);
  if (ctx.portrait) {
    // 直向：島嶼直立，鏡頭從南方上空俯看；整座島放進文字卡浮上來之前的上方空間（頁首下方到約 60% 高）
    const el = (62 * Math.PI) / 180, top = 0.08, bottom = 0.6;
    const D = (LENGTH * Math.sin(el) + 5) / ((bottom - top) * 2 * tv);
    const tz = ((0.5 - (top + bottom) / 2) * 2 * D * tv) / Math.sin(el); // 鏡頭看向島嶼南方一點，島嶼就落在畫面上半部
    return { pos: [0, D * Math.sin(el), tz + D * Math.cos(el)], target: [0, 0, tz] };
  }
  // 橫向：鏡頭在臺灣海峽上空往東看（畫面右方＝南方），左側留給文字，島嶼整個放進右側
  const th = tv * (ctx.W / ctx.H);
  // 左側文字欄約 500px；平板的文字面板較寬時，依實際量到的右緣（Story.astro 的 assets.textRight）再讓開
  const textFrac = Math.min(0.5, Math.max(Math.min(0.42, 500 / ctx.W), ((ctx.assets.textRight ?? 0) + 16) / ctx.W));
  const avail = 1 - textFrac - 0.03;
  const span = LENGTH + 4; // 南北長度＋兩端光圈
  const D = span / (2 * avail * th);
  const centerFrac = textFrac + avail / 2;
  const tz = -(centerFrac - 0.5) * 2 * D * th; // 鏡頭看向島嶼北方一點，島嶼就落在畫面右側
  const tx = 1.2;
  return { pos: [tx - D * Math.cos(ELEVATION), D * Math.sin(ELEVATION), tz], target: [tx, 0, tz] };
}

/** 地形座標 → 世界座標：把臺灣擺到共用鏡頭（DEFAULT_POSE）前面，看起來和從 pose() 斜看一樣。
 *  共用鏡頭的世界矩陣 × 斜看鏡頭的視圖矩陣；畫面尺寸改變時重算。 */
const views = new WeakMap<Ctx, { key: string; m: Matrix4 }>();
function view(ctx: Ctx): Matrix4 {
  const key = `${ctx.W}x${ctx.H}`;
  const hit = views.get(ctx);
  if (hit?.key === key) return hit.m;
  const { pos, target } = pose(ctx);
  const cam = new PerspectiveCamera();
  cam.position.set(...pos);
  cam.lookAt(...target);
  cam.updateMatrixWorld();
  const d = new PerspectiveCamera();
  d.position.set(...DEFAULT_POSE.pos);
  d.lookAt(...DEFAULT_POSE.target);
  d.updateMatrixWorld();
  const m = d.matrixWorld.clone().multiply(cam.matrixWorldInverse);
  views.set(ctx, { key, m });
  return m;
}
const tmpV = new Vector3();
/** 把一串 xyz（地形座標）就地轉成世界座標。 */
function toView(ctx: Ctx, arr: Float32Array) {
  const m = view(ctx);
  for (let i = 0; i < arr.length; i += 3) {
    tmpV.set(arr[i], arr[i + 1], arr[i + 2]).applyMatrix4(m);
    arr[i] = tmpV.x; arr[i + 1] = tmpV.y; arr[i + 2] = tmpV.z;
  }
  return arr;
}

let material: ShaderMaterial | null = null;
let texUrl = "";
let texRequested = false;
let mesh: Mesh | null = null;

export const terrain: Chapter = {
  id: "terrain",

  layout(ctx) {
    const a = ctx.assets.terrain as TerrainAssets;
    const { cityOfYear } = plan(ctx, a);
    const { L } = dims(a.meta);
    const N = ctx.N;
    const positions = new Float32Array(N * 3);
    const colors = new Float32Array(N * 3);
    const alpha = new Float32Array(N);
    const delay = new Float32Array(N);
    const years = ctx.data.years;
    const y0 = years[0], y1 = years[years.length - 1];
    // 每個縣市的粒子依年份由內往外排（向日葵排列），同一屆形成一圈
    const members = new Map<City, number[]>();
    for (let i = 0; i < N; i++) {
      const c = cityOfYear.get(years[ctx.data.y[i]]);
      if (c) members.set(c, [...(members.get(c) ?? []), i]);
    }
    const golden = Math.PI * (3 - Math.sqrt(5));
    const c = new Color();
    for (const [city, list] of members) {
      list.sort((p, q) => ctx.data.y[p] - ctx.data.y[q] || p - q);
      list.forEach((i, k) => {
        const rad = city.r * Math.sqrt((k + 0.5) / list.length), ang = k * golden;
        positions.set([city.x + Math.cos(ang) * rad, city.y, city.z + Math.sin(ang) * rad], i * 3);
        const year = years[ctx.data.y[i]];
        const ring = city.years.indexOf(year);
        c.copy(EMBER).lerp(SUNSET, 0.35 + 0.65 * ((year - y0) / (y1 - y0)));
        if (ring % 2 === 1) c.multiplyScalar(0.6); // 一深一淺，看得出一圈一圈
        if (ring === city.years.length - 1) c.lerp(GLOW, 0.45); // 最外圈（最近一屆）最亮
        colors.set([c.r, c.g, c.b], i * 3);
        alpha[i] = 1;
      });
    }
    const r = ctx.rng(2);
    for (let i = 0; i < N; i++) {
      const year = years[ctx.data.y[i]];
      if (!cityOfYear.has(year)) {
        // 舉辦地點待確認的屆次（2021）：在島嶼東方海面上空化成淡淡的光塵
        positions.set([(0.55 + r() * 0.12) * L * 0.5 + 4, 3 + r() * 3, (r() - 0.5) * 6], i * 3);
        const m = raw("#9FC9B6");
        colors.set([m.r, m.g, m.b], i * 3);
        alpha[i] = 0.25;
      }
      delay[i] = Math.min(1, ((year - y0) / (y1 - y0)) * 0.95 + ctx.seed[i] * 0.05); // 依年份先後落下
    }
    const layout: Layout = { positions, colors, alpha, delay, size: Math.max(2.2, chartPointSize(ctx) * 0.9), jitter: 0.015, blend: "normal" };
    const rv = ctx.rng(11), col = new Color();
    // 進場：光點先沿等高線畫出平面地圖（海岸先、山頂後），接著山脈升起、光點收攏成年輪（見檔案開頭）。
    // 轉場途中光點畫在地形上面（overlay），山脈隆起時還在平地上的光點才不會被擋住。
    const { pos: ct, order } = contourPoints(ctx, a, positions);
    const gc = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) {
      col.copy(raw("#7CF5B4")).lerp(raw("#C9FFE4"), order[i] < 0.35 ? 0.5 : rv() * 0.3); // 海岸線亮一點
      gc.set([col.r, col.g, col.b], i * 3);
    }
    layout.viaIn = { positions: toView(ctx, ct), colors: gc, jitter: 0.01, order1: order, spread: [0.6, 0.3], overlay: true };
    toView(ctx, positions);
    return layout;
  },

  labels(ctx) {
    const a = ctx.assets.terrain as TerrainAssets;
    const { cities } = plan(ctx, a);
    // 每個縣市一個標籤，放在光圈遠端（畫面上方）；依篇數排序，重疊時保留大的
    return [...cities].sort((p, q) => q.n - p.n).map((c): LabelAnchor => ({
      // 手機畫面小：只寫一行，避免標籤蓋住光圈
      text: ctx.portrait ? `${c.city} ${c.years.length} 屆` : `${c.city}・${c.years.length} 屆\n${c.n.toLocaleString()} 篇`,
      cls: "venue",
      at: (ctx.portrait ? tmpV.set(c.x, c.y + 0.1, c.z - c.r - 0.1) : tmpV.set(c.x + c.r + 0.1, c.y + 0.1, c.z)).applyMatrix4(view(ctx)).toArray(),
    }));
  },

  tip(i, ctx): Tip | null {
    const a = ctx.assets.terrain as TerrainAssets;
    const { cityOfYear, siteOfYear, counts } = plan(ctx, a);
    const year = ctx.data.years[ctx.data.y[i]];
    const c = cityOfYear.get(year);
    if (!c) return { kicker: `${year}・舉辦地點待確認`, text: `${counts.get(year)} 篇發表`, href: `${a.confBase}${year}/` };
    return { kicker: `${year}・${c.city}（第 ${c.years.indexOf(year) + 1} 圈）`, text: `${siteOfYear.get(year)}・${counts.get(year)} 篇發表`, href: `${a.confBase}${year}/` };
  },

  attach(scene: Scene, ctx) {
    const a = ctx.assets.terrain as TerrainAssets;
    const { L, W, yScale } = dims(a.meta);
    SINK_DEPTH = a.meta.maxElevation * yScale + 0.05; // 沉到最高峰也沒入海面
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
        uLift: { value: 1 }, uSink: { value: 0 }, uFill: { value: 1 }, uSea: { value: 0 }, uLine: { value: 0 }, uLineCol: { value: vec("#5E9E7E") },
      },
    });
    // 貼圖（約 550 KB）不在首屏下載：讀者開始往下捲動後（Story.astro 設 assets.scrolled）才在背景載入，
    // 地形章在故事後段，到這一章時早已載好；直接跳到地形章時，前一章就會開始載入
    texUrl = `${a.base}story/terrain-tex.webp`;
    mesh = new Mesh(geo, material);
    mesh.matrixAutoUpdate = false; // 位置由 view() 決定（見 update）
    mesh.visible = false;
    mesh.renderOrder = 1;
    scene.add(mesh);
  },

  update(_presence, _time, ctx, rel) {
    if (!material || !mesh) return;
    if ((ctx.assets.scrolled || rel > -1.8) && !texRequested) {
      texRequested = true;
      new TextureLoader().load(texUrl, (tex) => {
        tex.flipY = true;
        material!.uniforms.uTex.value = tex;
        ctx.assets.wake?.(); // 動畫閒置停止時，貼圖載入後要再畫一次
      });
    }
    const U = material.uniforms;
    let o = 0, lift = 1, fill = 1, sink = 0, line = 0;
    if (rel > -1 && rel <= 0) {
      // 進場：光點畫好等高線後（前半段），地形從平地隆起、同時浮現
      const e = rel + 1;
      o = 1; lift = ramp(e, 0.5, 0.95); fill = ramp(e, 0.5, 0.85);
    } else if (rel > 0 && rel < 1) {
      // 離場：先褪成線稿，再整座往下沉（海岸先被淹沒、山頂最後）
      o = 1; line = ramp(rel, 0, 0.3); sink = ramp(rel, 0.3, 0.75);
    }
    if (mesh.userData.view !== view(ctx)) {
      mesh.userData.view = view(ctx);
      mesh.matrix.copy(view(ctx));
      mesh.matrixWorldNeedsUpdate = true;
    }
    U.uSink.value = sink * SINK_DEPTH;
    U.uOpacity.value = o; U.uLift.value = Math.max(0.001, lift); U.uFill.value = fill; U.uSea.value = sink > 0 ? 1 : 0; U.uLine.value = line;
    mesh.visible = o > 0.01 && sink < 0.999 && U.uTex.value !== null;
  },
};
