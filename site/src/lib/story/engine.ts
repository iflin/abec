// 首頁粒子故事的引擎：渲染器、粒子系統、鏡頭、標籤、滑鼠選取。
//
// 每一顆粒子是一篇真實的發表。每一章提供一種「排列」（Layout：每顆粒子的位置，可選顏色），
// 捲動時在「目前章節」與「下一章」兩種排列之間插值。換章時只把兩組排列寫進 from／to 緩衝區，
// 所以章節數量不受著色器限制（取代原本寫死 A→B→C 三組屬性的做法）。
import {
  AdditiveBlending, NormalBlending, BufferAttribute, BufferGeometry, PerspectiveCamera, Points, Scene,
  ShaderMaterial, Vector2, Vector3, WebGLRenderer,
} from "three";

export type TaxonSummary = { key: string; name: string; count: number; top: string[] };
export type StoryData = {
  years: number[]; y: number[]; t: number[];
  /** 主要分類群（TAXA_ORDER 的索引，-1 為未標註）。 */
  x: number[];
  id: string[]; title: string[];
  taxa: TaxonSummary[];
  net: { nodes: { id: string; name: string; count: number; x: number; y: number }[]; edges: [number, number, number][]; r: number };
  /** 每篇發表所屬的研究者節點（-1 為無）。 */
  n: number[];
  /** 研究主題（TOPIC_ORDER 的索引，-1 為無）與主題名稱。 */
  k: number[];
  topics: string[];
};

/** 一種粒子排列。positions 長度 N*3；colors 省略時沿用粒子的預設色（依發表形式）。 */
export type Layout = {
  positions: Float32Array;
  colors?: Float32Array;
  /** 粒子大小（世界單位換算後的像素基準）與晃動幅度。 */
  size: number;
  jitter: number;
  /** 粒子整體亮度（0–1），讓背景星塵可以變暗。 */
  alpha?: Float32Array;
  /** 進入這個排列時每顆粒子的出場順序（0 先、1 後）；省略時隨機。 */
  delay?: Float32Array;
  /** 混色方式：預設疊加（發光感）；有地形等實體背景時用一般混色，顏色才不會過曝。 */
  blend?: "additive" | "normal";
  /** 進入這個排列時，粒子先到中途排列再到這裡（前半段 from→via、後半段 via→to）。 */
  viaIn?: Via;
  /** 離開這個排列到下一章時的中途排列（下一章沒有 viaIn 時才用）。 */
  viaOut?: Via;
  /** 進入這個排列時，粒子延後到 mix 到達這個值才開始移動（沒有中途排列時）。 */
  start?: number;
  /** 進入這個排列時，粒子在 mix 到達這個值時全部到位（沒有中途排列時，預設 1）；之後留給這一章自己的物件（例如關係線）出場。 */
  end?: number;
  /** 進入／離開這一章時，鏡頭只在 mix 的這段區間內移動（預設 [0, 1]）。 */
  camIn?: [number, number];
  camOut?: [number, number];
};
/** 中途排列：位置必填，顏色、亮度省略時沿用目標排列；jitter 是中途額外的晃動幅度。 */
export type Via = {
  positions: Float32Array; colors?: Float32Array; alpha?: Float32Array; jitter?: number;
  /** 前半段（到中途排列）與後半段（離開中途排列）各粒子的先後（0–1）；未指定時前半段隨機、後半段依目標排列的 delay。 */
  order1?: Float32Array; order2?: Float32Array;
  /** 先後拉開的幅度（佔各半段的比例，預設 [0.3, 0.4]）；越大越像依序畫出來，單顆粒子移動得越快。 */
  spread?: [number, number];
  /** 轉場途中光點畫在所有物件上面（不被地形遮住，例如山脈隆起時還躺在平地上的光點）。 */
  overlay?: boolean;
};

/** 滑鼠提示：文字與點選後前往的網址。 */
export type Tip = { kicker: string; text: string; href: string };

export type CameraPose = { pos: [number, number, number]; target: [number, number, number] };
/** icon：分類群剪影的鍵（由 Story.astro 以內建的 SVG 線稿呈現，不接受任意 HTML）。 */
export type LabelAnchor = { text: string; at: [number, number, number]; cls?: string; icon?: string };
export type Label = { text: string; x: number; y: number; cls?: string; icon?: string };

export type Ctx = {
  data: StoryData;
  N: number;
  W: number;
  H: number;
  /** 鏡頭在預設位置時，z=0 平面上可見的寬高（世界單位）。 */
  visW: number;
  visH: number;
  portrait: boolean;
  seed: Float32Array;
  rng: (seed: number) => () => number;
  /** 章節需要的預先載入資料（例如地形），由 Story.astro 載入後傳入。 */
  assets: Record<string, any>;
};

export interface Chapter {
  id: string;
  /** 依畫面尺寸計算排列（畫面縮放時會重新呼叫）。 */
  layout(ctx: Ctx): Layout;
  camera?(ctx: Ctx): CameraPose;
  labels?(ctx: Ctx): LabelAnchor[];
  /** 章節自己的 3D 物件（地形、連線等）；progress：0 = 完全不在、1 = 完全在這一章。 */
  attach?(scene: Scene, ctx: Ctx): void;
  /** rel = 目前章節位置 − 本章序號：−1→0 是進場，0→1 是離場。 */
  update?(presence: number, time: number, ctx: Ctx, rel: number): void;
  /** 滑過粒子時的提示；省略時顯示該篇題目。 */
  tip?(i: number, ctx: Ctx): Tip | null;
}

// 預設色（依發表形式：0 口頭、1 海報、2 專題演講、3 形式未定）
export const TYPE_COLORS: [number, number, number][] = [
  [0.486, 0.961, 0.706], // 螢光綠 #7CF5B4
  [1.0, 0.71, 0.278], // 琥珀 #FFB547
  [0.91, 0.945, 0.925], // 月白
  [0.62, 0.79, 0.71], // 淡綠灰
];
export const FOV = 40;
export const CAM_Z = 50;
export const DEFAULT_POSE: CameraPose = { pos: [0, 0, CAM_Z], target: [0, 0, 0] };

const vertex = /* glsl */ `
  attribute vec3 pFrom;
  attribute vec3 pTo;
  attribute vec3 cFrom;
  attribute vec3 cTo;
  attribute float aFrom;
  attribute float aTo;
  attribute float aSeed;
  attribute float aDelay;
  attribute float aIndex;
  attribute vec3 pVia;
  attribute vec3 cVia;
  attribute float aVia;
  attribute vec2 aViaOrd;
  uniform float uHasVia;
  uniform vec2 uViaOrd;
  uniform vec2 uViaSpread;
  uniform float uViaJitter;
  uniform float uStart;
  uniform float uEnd;
  uniform float uMix;
  uniform float uTime;
  uniform float uSizeFrom;
  uniform float uSizeTo;
  uniform float uJitterFrom;
  uniform float uJitterTo;
  uniform float uPR;
  uniform float uHover;
  varying vec3 vColor;
  varying float vAlpha;
  float ease(float x) { return x < 0.5 ? 4.0 * x * x * x : 1.0 - pow(-2.0 * x + 2.0, 3.0) / 2.0; }
  void main() {
    float m, al, amp;
    vec3 p, col;
    if (uHasVia > 0.5) {
      // 兩段式：前半段到中途排列（隨機先後），後半段到目標排列（依 aDelay 先後）
      float o1 = mix(aSeed, aViaOrd.x, uViaOrd.x), o2 = mix(aDelay, aViaOrd.y, uViaOrd.y);
      float s1 = uViaSpread.x * 0.5, s2 = uViaSpread.y * 0.5;
      float t1 = ease(clamp((uMix - o1 * s1) / (0.5 - s1), 0.0, 1.0));
      float t2 = ease(clamp((uMix - 0.5 - o2 * s2) / (0.5 - s2), 0.0, 1.0));
      p = mix(mix(pFrom, pVia, t1), pTo, t2);
      col = mix(mix(cFrom, cVia, t1), cTo, t2);
      al = mix(mix(aFrom, aVia, t1), aTo, t2);
      m = t2;
      amp = mix(uJitterFrom, uJitterTo, m) + uViaJitter * t1 * (1.0 - t2);
    } else {
      m = ease(clamp((clamp((uMix - uStart) / (uEnd - uStart), 0.0, 1.0) - aDelay * 0.4) / 0.6, 0.0, 1.0));
      p = mix(pFrom, pTo, m);
      col = mix(cFrom, cTo, m);
      al = mix(aFrom, aTo, m);
      amp = mix(uJitterFrom, uJitterTo, m);
    }
    p += amp * vec3(sin(uTime * 0.25 + aSeed * 40.0), cos(uTime * 0.2 + aSeed * 31.0), sin(uTime * 0.15 + aSeed * 17.0));
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mv;
    float hov = 1.0 - step(0.5, abs(aIndex - uHover));
    float twinkle = 0.75 + 0.25 * sin(uTime * 1.3 + aSeed * 60.0);
    float size = mix(uSizeFrom, uSizeTo, m);
    gl_PointSize = size * uPR * (1.0 + hov * 1.6) * (${CAM_Z.toFixed(1)} / max(-mv.z, 1.0));
    vColor = mix(col, vec3(1.0), hov * 0.7);
    vAlpha = al * mix(twinkle, 1.0, clamp(1.0 - amp, 0.0, 1.0)) * clamp(1.0 - (-mv.z - 60.0) / 90.0, 0.15, 1.0);
  }
`;
const fragment = /* glsl */ `
  uniform float uFade;
  varying vec3 vColor;
  varying float vAlpha;
  void main() {
    float r = length(gl_PointCoord - 0.5);
    if (r > 0.5) discard;
    float core = smoothstep(0.5, 0.0, r);
    float glow = core * core;
    gl_FragColor = vec4(vColor * (0.7 + glow * 0.9), (core * 0.6 + glow * 0.6) * vAlpha * uFade);
  }
`;

const ease = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
export const smooth = (x: number) => { const t = clamp01(x); return t * t * (3 - 2 * t); };

export function rng(seed: number) {
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function createEngine(canvas: HTMLCanvasElement, data: StoryData, chapters: Chapter[], assets: Record<string, any> = {}) {
  const N = data.id.length;
  // 高解析度螢幕（DPR ≥ 2）本身就夠細，不開反鋸齒以減輕 GPU 負擔
  const renderer = new WebGLRenderer({ canvas, antialias: (window.devicePixelRatio || 1) < 2, alpha: true, powerPreference: "high-performance" });
  renderer.setClearColor(0x000000, 0);
  const scene = new Scene();
  const camera = new PerspectiveCamera(FOV, 1, 0.1, 600);
  camera.position.set(...DEFAULT_POSE.pos);

  const seed = new Float32Array(N);
  const index = new Float32Array(N);
  const baseColor = new Float32Array(N * 3);
  const r0 = rng(1986);
  for (let i = 0; i < N; i++) {
    seed[i] = r0();
    index[i] = i;
    baseColor.set(TYPE_COLORS[data.t[i]], i * 3);
  }
  const ones = new Float32Array(N).fill(1);

  const geo = new BufferGeometry();
  const attr = (n: number, size: number) => new BufferAttribute(new Float32Array(n * size), size);
  const A = {
    pFrom: attr(N, 3), pTo: attr(N, 3), cFrom: attr(N, 3), cTo: attr(N, 3), aFrom: attr(N, 1), aTo: attr(N, 1),
    pVia: attr(N, 3), cVia: attr(N, 3), aVia: attr(N, 1), aViaOrd: attr(N, 2),
  };
  for (const [k, v] of Object.entries(A)) geo.setAttribute(k, v);
  geo.setAttribute("position", A.pFrom);
  geo.setAttribute("aSeed", new BufferAttribute(seed, 1));
  const delay = new BufferAttribute(new Float32Array(seed), 1);
  geo.setAttribute("aDelay", delay);
  geo.setAttribute("aIndex", new BufferAttribute(index, 1));

  const uniforms = {
    uMix: { value: 0 }, uTime: { value: 0 }, uPR: { value: 1 }, uHover: { value: -1 }, uFade: { value: 1 },
    uSizeFrom: { value: 4 }, uSizeTo: { value: 4 }, uJitterFrom: { value: 1 }, uJitterTo: { value: 1 },
    uHasVia: { value: 0 }, uViaJitter: { value: 0 }, uStart: { value: 0 }, uEnd: { value: 1 },
    uViaOrd: { value: new Vector2(0, 0) }, uViaSpread: { value: new Vector2(0.3, 0.4) },
  };
  const mat = new ShaderMaterial({
    vertexShader: vertex, fragmentShader: fragment, uniforms,
    transparent: true, depthWrite: false, blending: AdditiveBlending,
  });
  const points = new Points(geo, mat);
  points.frustumCulled = false;
  points.renderOrder = 10;
  scene.add(points);

  const ctx: Ctx = { data, N, W: 1, H: 1, visW: 1, visH: 1, portrait: false, seed, rng, assets };
  let layouts: Layout[] = [];
  let poses: CameraPose[] = [];
  let anchors: LabelAnchor[][] = [];
  let loadedPair = [-1, -1];
  let attached = false;
  let via: Via | null = null;
  let camSpan: [number, number] = [0, 1];

  function computeAll() {
    ctx.visH = 2 * CAM_Z * Math.tan((FOV * Math.PI) / 360);
    ctx.visW = ctx.visH * (ctx.W / ctx.H);
    ctx.portrait = ctx.W / ctx.H < 0.85;
    layouts = chapters.map((c) => c.layout(ctx));
    poses = chapters.map((c) => c.camera?.(ctx) ?? DEFAULT_POSE);
    anchors = chapters.map((c) => c.labels?.(ctx) ?? []);
    if (!attached) { chapters.forEach((c) => c.attach?.(scene, ctx)); attached = true; }
    loadedPair = [-1, -1];
  }

  function loadPair(a: number, b: number) {
    if (loadedPair[0] === a && loadedPair[1] === b) return;
    const la = layouts[a], lb = layouts[b];
    (A.pFrom.array as Float32Array).set(la.positions);
    (A.pTo.array as Float32Array).set(lb.positions);
    (A.cFrom.array as Float32Array).set(la.colors ?? baseColor);
    (A.cTo.array as Float32Array).set(lb.colors ?? baseColor);
    (A.aFrom.array as Float32Array).set(la.alpha ?? ones);
    (A.aTo.array as Float32Array).set(lb.alpha ?? ones);
    (delay.array as Float32Array).set(lb.delay ?? seed);
    via = lb.viaIn ?? la.viaOut ?? null;
    if (via) {
      (A.pVia.array as Float32Array).set(via.positions);
      (A.cVia.array as Float32Array).set(via.colors ?? lb.colors ?? baseColor);
      (A.aVia.array as Float32Array).set(via.alpha ?? lb.alpha ?? ones);
      const ord = A.aViaOrd.array as Float32Array;
      for (let i = 0; i < N; i++) { ord[i * 2] = via.order1?.[i] ?? 0; ord[i * 2 + 1] = via.order2?.[i] ?? 0; }
    }
    uniforms.uHasVia.value = via ? 1 : 0;
    uniforms.uViaJitter.value = via?.jitter ?? 0;
    uniforms.uViaOrd.value.set(via?.order1 ? 1 : 0, via?.order2 ? 1 : 0);
    uniforms.uViaSpread.value.set(...(via?.spread ?? [0.3, 0.4]));
    uniforms.uStart.value = via ? 0 : lb.start ?? 0;
    uniforms.uEnd.value = via ? 1 : lb.end ?? 1;
    camSpan = lb.camIn ?? la.camOut ?? [0, 1];
    delay.needsUpdate = true;
    for (const v of Object.values(A)) v.needsUpdate = true;
    uniforms.uSizeFrom.value = la.size; uniforms.uSizeTo.value = lb.size;
    uniforms.uJitterFrom.value = la.jitter; uniforms.uJitterTo.value = lb.jitter;
    loadedPair = [a, b];
  }

  function resize(w: number, h: number) {
    ctx.W = Math.max(1, w); ctx.H = Math.max(1, h);
    // 觸控裝置（手機、平板）最多 1.5 倍解析度：畫素少一半，粒子仍清楚，也比較省電
    const pr = Math.min(window.devicePixelRatio || 1, matchMedia("(pointer: coarse)").matches ? 1.5 : 2);
    renderer.setPixelRatio(pr);
    renderer.setSize(ctx.W, ctx.H, false);
    uniforms.uPR.value = pr;
    camera.aspect = ctx.W / ctx.H;
    camera.updateProjectionMatrix();
    computeAll();
  }

  // 目前的章節位置：pos ∈ [0, chapters.length - 1]，整數部分為章節、小數部分為往下一章的進度
  let pos = 0;
  const camPos = new Vector3(...DEFAULT_POSE.pos);
  const camTarget = new Vector3(...DEFAULT_POSE.target);
  const tmpA = new Vector3(), tmpB = new Vector3(), tmp = new Vector3();
  const prevTarget = new Vector3();
  let mx = 0, my = 0;
  let motion = Infinity; // 上一格鏡頭移動量（平方），接近 0 表示畫面已靜止

  function pair() {
    const k = Math.min(Math.floor(pos), chapters.length - 1);
    const next = Math.min(k + 1, chapters.length - 1);
    return { k, next, mix: next === k ? 0 : pos - k };
  }

  function render(time: number, p: number, hover: number, fade = 1) {
    pos = Math.max(0, Math.min(chapters.length - 1, p));
    const { k, next, mix } = pair();
    loadPair(k, next);
    uniforms.uMix.value = mix;
    mat.depthTest = !(via?.overlay && mix > 0.001 && mix < 0.999);
    uniforms.uTime.value = time;
    uniforms.uHover.value = hover;
    uniforms.uFade.value = fade;
    const blend = layouts[Math.round(pos)]?.blend === "normal" ? NormalBlending : AdditiveBlending;
    if (mat.blending !== blend) { mat.blending = blend; mat.needsUpdate = true; }
    // 鏡頭：兩章姿勢之間平滑插值，加上一點滑鼠視差
    const e = smooth((mix - camSpan[0]) / (camSpan[1] - camSpan[0]));
    tmpA.set(...poses[k].pos).lerp(tmpB.set(...poses[next].pos), e);
    const par = 1.6 * (1 - Math.min(1, Math.abs(pos - Math.round(pos)) * 4)) * (k === 0 && mix < 0.5 ? 1 : 0.35);
    tmpA.x += mx * par; tmpA.y += -my * par;
    camPos.lerp(tmpA, 0.08);
    tmpA.set(...poses[k].target).lerp(tmpB.set(...poses[next].target), e);
    camTarget.lerp(tmpA, 0.08);
    motion = camera.position.distanceToSquared(camPos) + prevTarget.distanceToSquared(camTarget);
    prevTarget.copy(camTarget);
    camera.position.copy(camPos);
    camera.lookAt(camTarget);
    // 各章自己的物件
    chapters.forEach((c, i) => c.update?.(Math.max(0, 1 - Math.abs(pos - i)), time, ctx, pos - i));
    renderer.render(scene, camera);
  }

  /** 每顆粒子目前的位置（與著色器相同公式，用來判斷滑鼠指到哪一顆）。 */
  function currentPos(i: number, out: Vector3) {
    const { k, next, mix } = pair();
    const la = layouts[k], lb = layouts[next];
    const t = uniforms.uTime.value, sd = seed[i], dl = (lb.delay ?? seed)[i];
    const P = (arr: Float32Array, j: number) => arr[i * 3 + j];
    let amp: number;
    const xyz = [0, 1, 2].map((j) => {
      if (via) {
        const [s1, s2] = (via.spread ?? [0.3, 0.4]).map((v) => v * 0.5);
        const o1 = via.order1?.[i] ?? sd, o2 = via.order2?.[i] ?? dl;
        const t1 = ease(clamp01((mix - o1 * s1) / (0.5 - s1))), t2 = ease(clamp01((mix - 0.5 - o2 * s2) / (0.5 - s2)));
        amp = la.jitter + (lb.jitter - la.jitter) * t2 + (via.jitter ?? 0) * t1 * (1 - t2);
        const a = P(la.positions, j) + (P(via.positions, j) - P(la.positions, j)) * t1;
        return a + (P(lb.positions, j) - a) * t2;
      }
      const st = via ? 0 : lb.start ?? 0, en = via ? 1 : lb.end ?? 1;
      const m = ease(clamp01((clamp01((mix - st) / (en - st)) - dl * 0.4) / 0.6));
      amp = la.jitter + (lb.jitter - la.jitter) * m;
      return P(la.positions, j) + (P(lb.positions, j) - P(la.positions, j)) * m;
    });
    out.set(xyz[0] + amp! * Math.sin(t * 0.25 + sd * 40), xyz[1] + amp! * Math.cos(t * 0.2 + sd * 31), xyz[2] + amp! * Math.sin(t * 0.15 + sd * 17));
    return out;
  }

  function pick(x: number, y: number): number {
    camera.updateMatrixWorld();
    const { k, next, mix } = pair();
    const alpha = (i: number) => {
      const a = layouts[k].alpha?.[i] ?? 1, b = layouts[next].alpha?.[i] ?? 1;
      return a + (b - a) * mix;
    };
    const size = uniforms.uSizeFrom.value + (uniforms.uSizeTo.value - uniforms.uSizeFrom.value) * mix;
    let best = -1, bestD = Math.max(10, size * 0.9) ** 2;
    for (let i = 0; i < N; i++) {
      if (alpha(i) < 0.3) continue; // 淡化的背景粒子不選
      currentPos(i, tmp).project(camera);
      if (tmp.z > 1) continue;
      const sx = (tmp.x * 0.5 + 0.5) * ctx.W, sy = (-tmp.y * 0.5 + 0.5) * ctx.H;
      const dd = (sx - x) ** 2 + (sy - y) ** 2;
      if (dd < bestD) { bestD = dd; best = i; }
    }
    return best;
  }

  /** 目前章節的標籤與可見度（只在接近整數章節位置時顯示）。 */
  function labels(): { items: Label[]; opacity: number } {
    const nearest = Math.round(pos);
    const opacity = clamp01(1 - Math.abs(pos - nearest) * 4);
    if (opacity <= 0) return { items: [], opacity: 0 };
    camera.updateMatrixWorld();
    const items = (anchors[nearest] ?? []).map((l) => {
      tmp.set(...l.at).project(camera);
      return { text: l.text, cls: l.cls, icon: l.icon, x: (tmp.x * 0.5 + 0.5) * ctx.W, y: (-tmp.y * 0.5 + 0.5) * ctx.H };
    });
    return { items, opacity };
  }

  /** 目前最接近的章節對粒子 i 的提示。 */
  function tip(i: number): Tip | null {
    const c = chapters[Math.round(pos)];
    return c.tip ? c.tip(i, ctx) : null;
  }

  return {
    resize, render, pick, labels, tip, ctx, scene, camera,
    pointer(nx: number, ny: number) { mx = nx; my = ny; },
    /** 章節位置（給標籤、提示框使用）。 */
    get position() { return pos; },
    /** 鏡頭已停住（標籤位置不會再變，可以不重算）。 */
    get settled() { return motion < 1e-8; },
    dispose() { geo.dispose(); mat.dispose(); renderer.dispose(); },
  };
}
