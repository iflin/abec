// 首頁粒子故事的 Three.js 場景。
// 每一顆粒子就是一篇真實的發表。粒子有三組位置：
//   A：開場時漂浮在夜林霧氣中的雲
//   B：依年份堆成的柱狀圖（綠＝口頭、琥珀＝海報）
//   C：收束成搜尋框的光帶（進入資料庫）
// 捲動進度驅動 uAB（A→B）與 uBC（B→C）兩個轉場值，位置在 GPU 上插值。
import {
  AdditiveBlending, BufferAttribute, BufferGeometry, PerspectiveCamera, Points, Scene,
  ShaderMaterial, Vector3, WebGLRenderer,
} from "three";

export type StoryData = { years: number[]; y: number[]; t: number[]; id: string[]; title: string[] };
export type Label = { text: string; x: number; y: number; gap?: boolean; side?: boolean };

// 形式：0 口頭、1 海報、2 專題演講、3 形式未定
const COLORS: [number, number, number][] = [
  [0.486, 0.961, 0.706], // 螢光綠 #7CF5B4
  [1.0, 0.71, 0.278], // 琥珀 #FFB547
  [0.91, 0.945, 0.925], // 月白
  [0.62, 0.79, 0.71], // 淡綠灰
];
// 柱內堆疊順序：口頭在下、海報在上
const STACK_RANK = [0, 3, 1, 2];
const FOV = 40;
const CAM_Z = 50;
const COLS_WIDE = 5; // 橫向畫面：每根柱子寬幾顆
const COLS_TALL = 5; // 直向畫面：柱子間距較小，填滿畫面高度
const GAP_SLOTS = 3; // 缺漏年份（2019–2025）留的空位

const vertex = /* glsl */ `
  attribute vec3 pA;
  attribute vec3 pB;
  attribute vec3 pC;
  attribute vec3 aColor;
  attribute float aSeed;
  attribute float aIndex;
  uniform float uAB;
  uniform float uBC;
  uniform float uTime;
  uniform float uSize;
  uniform float uPR;
  uniform float uHover;
  varying vec3 vColor;
  varying float vAlpha;
  float ease(float x) { return x < 0.5 ? 4.0 * x * x * x : 1.0 - pow(-2.0 * x + 2.0, 3.0) / 2.0; }
  void main() {
    float d = aSeed * 0.4;
    float a = ease(clamp((uAB - d) / 0.6, 0.0, 1.0));
    float b = ease(clamp((uBC - d) / 0.6, 0.0, 1.0));
    vec3 p = mix(mix(pA, pB, a), pC, b);
    float settle = max(a, b);
    float amp = mix(1.2, 0.04, settle);
    p += amp * vec3(sin(uTime * 0.25 + aSeed * 40.0), cos(uTime * 0.2 + aSeed * 31.0), sin(uTime * 0.15 + aSeed * 17.0));
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mv;
    float hov = 1.0 - step(0.5, abs(aIndex - uHover));
    float twinkle = 0.7 + 0.3 * sin(uTime * 1.3 + aSeed * 60.0);
    // 雲的階段粒子較大、較亮，收束成圖表後縮回圖表間距
    gl_PointSize = uSize * uPR * mix(2.4, 1.0, settle) * (1.0 + hov * 1.6) * (${CAM_Z.toFixed(1)} / -mv.z);
    vColor = mix(aColor, vec3(1.0), hov * 0.7);
    vAlpha = mix(twinkle, 1.0, settle) * clamp(1.0 - (-mv.z - 40.0) / 70.0, 0.2, 1.0);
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

// 與著色器相同的計算，用在 CPU 端判斷滑鼠指到哪一顆
const ease = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
const clamp01 = (x: number) => Math.min(1, Math.max(0, x));

function rng(seed: number) {
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function createStory(canvas: HTMLCanvasElement, data: StoryData) {
  const N = data.id.length;
  const renderer = new WebGLRenderer({ canvas, antialias: false, alpha: true, powerPreference: "high-performance" });
  renderer.setClearColor(0x000000, 0);
  const scene = new Scene();
  const camera = new PerspectiveCamera(FOV, 1, 0.1, 400);
  camera.position.set(0, 0, CAM_Z);

  const geo = new BufferGeometry();
  const pA = new Float32Array(N * 3);
  const pB = new Float32Array(N * 3);
  const pC = new Float32Array(N * 3);
  const color = new Float32Array(N * 3);
  const seed = new Float32Array(N);
  const index = new Float32Array(N);
  const rand = rng(1986);
  for (let i = 0; i < N; i++) {
    seed[i] = rand();
    index[i] = i;
    color.set(COLORS[data.t[i]], i * 3);
  }
  // 每篇在該年柱子裡的堆疊位置
  const slotOf: number[] = new Array(N);
  const stackPos: number[] = new Array(N);
  const yearSlot: number[] = [];
  let slot = 0;
  data.years.forEach((y, k) => {
    if (k > 0 && y - data.years[k - 1] > 1) slot += GAP_SLOTS;
    yearSlot[k] = slot++;
  });
  const slotCount = slot;
  const gapAt = data.years.findIndex((y, k) => k > 0 && y - data.years[k - 1] > 1);
  const byYear: number[][] = data.years.map(() => []);
  for (let i = 0; i < N; i++) byYear[data.y[i]].push(i);
  let maxCount = 0;
  for (const list of byYear) {
    list.sort((a, b) => STACK_RANK[data.t[a]] - STACK_RANK[data.t[b]] || a - b);
    list.forEach((i, k) => { stackPos[i] = k; slotOf[i] = yearSlot[data.y[i]]; });
    maxCount = Math.max(maxCount, list.length);
  }

  geo.setAttribute("position", new BufferAttribute(pA, 3)); // 供視錐裁切計算用
  geo.setAttribute("pA", new BufferAttribute(pA, 3));
  geo.setAttribute("pB", new BufferAttribute(pB, 3));
  geo.setAttribute("pC", new BufferAttribute(pC, 3));
  geo.setAttribute("aColor", new BufferAttribute(color, 3));
  geo.setAttribute("aSeed", new BufferAttribute(seed, 1));
  geo.setAttribute("aIndex", new BufferAttribute(index, 1));

  const uniforms = {
    uAB: { value: 0 }, uBC: { value: 0 }, uTime: { value: 0 }, uSize: { value: 4 },
    uPR: { value: 1 }, uHover: { value: -1 }, uFade: { value: 1 },
  };
  const mat = new ShaderMaterial({
    vertexShader: vertex, fragmentShader: fragment, uniforms,
    transparent: true, depthWrite: false, blending: AdditiveBlending,
  });
  const points = new Points(geo, mat);
  points.frustumCulled = false;
  scene.add(points);

  let W = 1, H = 1, visW = 1, visH = 1, portrait = false;
  let labelAnchors: { text: string; v: Vector3; gap?: boolean; side?: boolean }[] = [];

  function layout() {
    visH = 2 * CAM_Z * Math.tan((FOV * Math.PI) / 360);
    visW = visH * (W / H);
    portrait = W / H < 0.85;
    const r = rng(42);
    // A：霧中的雲，比畫面再寬一些
    for (let i = 0; i < N; i++) {
      pA[i * 3] = (r() * 2 - 1) * visW * 0.75;
      pA[i * 3 + 1] = (r() * 2 - 1) * visH * 0.7;
      pA[i * 3 + 2] = -r() * 60 + 8;
    }
    // B：柱狀圖。橫向畫面：年份沿 x 軸、柱子往上長，留左側給文字；直向畫面：年份由上而下、柱子往右長
    const COLS = portrait ? COLS_TALL : COLS_WIDE;
    const slotW = COLS + (portrait ? 1 : 2);
    const maxRows = Math.ceil(maxCount / COLS);
    labelAnchors = [];
    let s: number, x0: number, y0: number;
    if (!portrait) {
      const regionW = visW * 0.56, regionH = visH * 0.62;
      s = Math.min(regionW / (slotCount * slotW), regionH / maxRows);
      x0 = visW * 0.15 - (slotCount * slotW * s) / 2;
      y0 = -visH * 0.34;
    } else {
      // 直向：上方留給章節標題，年份由上而下排列，左側留給年份標籤
      const regionW = visW * 0.7, regionH = visH * 0.6;
      s = Math.min(regionW / maxRows, regionH / (slotCount * slotW));
      x0 = -visW * 0.3;
      y0 = visH * 0.19;
    }
    for (let i = 0; i < N; i++) {
      const col = stackPos[i] % COLS, row = Math.floor(stackPos[i] / COLS);
      const along = (slotOf[i] * slotW + col) * s;
      if (!portrait) {
        pB[i * 3] = x0 + along;
        pB[i * 3 + 1] = y0 + row * s;
      } else {
        pB[i * 3] = x0 + row * s;
        pB[i * 3 + 1] = y0 - along;
      }
      pB[i * 3 + 2] = (seed[i] - 0.5) * 0.3;
    }
    data.years.forEach((y, k) => {
      const show = k === 0 || k === data.years.length - 1 || y % 5 === 0;
      if (!show) return;
      const c = (yearSlot[k] * slotW + (COLS - 1) / 2) * s;
      labelAnchors.push({
        text: String(y), side: portrait,
        v: portrait ? new Vector3(x0 - 0.5, y0 - c, 0) : new Vector3(x0 + c, y0 - s * 2.2, 0),
      });
    });
    if (gapAt > 0) {
      const c = ((yearSlot[gapAt] - (GAP_SLOTS + 1) / 2) * slotW + (COLS - 1) / 2) * s;
      labelAnchors.push({
        text: "2019–25\n徵集中", gap: true,
        side: portrait,
        v: portrait ? new Vector3(x0 + maxRows * s * 0.55, y0 - c, 0) : new Vector3(x0 + c, y0 + maxRows * s * 0.45, 0),
      });
    }
    // C：收束成搜尋框形狀的光帶（圓角矩形外框），位在畫面中央
    // 尺寸對齊畫面中央的搜尋框（寬 min(560px, 畫面寬 − 32px)、高 60px）
    const unitPx = H / visH;
    const bw = Math.min(560, W - 32) / unitPx + 0.8, bh = 60 / unitPx + 0.8;
    const per = 2 * (bw + bh);
    for (let i = 0; i < N; i++) {
      let d = ((i * 0.618034) % 1) * per;
      let x: number, y: number;
      if (d < bw) { x = -bw / 2 + d; y = bh / 2; }
      else if ((d -= bw) < bh) { x = bw / 2; y = bh / 2 - d; }
      else if ((d -= bh) < bw) { x = bw / 2 - d; y = -bh / 2; }
      else { d -= bw; x = -bw / 2; y = -bh / 2 + d; }
      const j = (r() - 0.5) * 0.35;
      pC[i * 3] = x + j;
      pC[i * 3 + 1] = y + (r() - 0.5) * 0.35;
      pC[i * 3 + 2] = (r() - 0.5) * 0.4;
    }
    for (const name of ["position", "pA", "pB", "pC"]) geo.getAttribute(name).needsUpdate = true;
    // 粒子大小：柱狀圖中相鄰粒子的像素間距 × 0.9
    uniforms.uSize.value = Math.max(2.4, s * unitPx * 1.35);
  }

  function resize(w: number, h: number) {
    W = Math.max(1, w); H = Math.max(1, h);
    const pr = Math.min(window.devicePixelRatio || 1, 2);
    renderer.setPixelRatio(pr);
    renderer.setSize(W, H, false);
    uniforms.uPR.value = pr;
    camera.aspect = W / H;
    camera.updateProjectionMatrix();
    layout();
  }

  // 目前每顆粒子的位置（與著色器相同公式）
  const tmp = new Vector3();
  function currentPos(i: number, out: Vector3) {
    const d = seed[i] * 0.4;
    const a = ease(clamp01((uniforms.uAB.value - d) / 0.6));
    const b = ease(clamp01((uniforms.uBC.value - d) / 0.6));
    const amp = 1.2 + (0.04 - 1.2) * Math.max(a, b);
    const t = uniforms.uTime.value, sd = seed[i];
    for (let k = 0; k < 3; k++) {
      const ab = pA[i * 3 + k] + (pB[i * 3 + k] - pA[i * 3 + k]) * a;
      (out as any).setComponent(k, ab + (pC[i * 3 + k] - ab) * b);
    }
    out.x += amp * Math.sin(t * 0.25 + sd * 40);
    out.y += amp * Math.cos(t * 0.2 + sd * 31);
    out.z += amp * Math.sin(t * 0.15 + sd * 17);
    return out;
  }

  /** 找出螢幕座標 (x, y) 附近最近的粒子；沒有則回傳 -1。 */
  function pick(x: number, y: number): number {
    camera.updateMatrixWorld();
    let best = -1, bestD = Math.max(10, uniforms.uSize.value * 0.9) ** 2;
    for (let i = 0; i < N; i++) {
      currentPos(i, tmp).project(camera);
      if (tmp.z > 1) continue;
      const sx = (tmp.x * 0.5 + 0.5) * W, sy = (-tmp.y * 0.5 + 0.5) * H;
      const dd = (sx - x) ** 2 + (sy - y) ** 2;
      if (dd < bestD) { bestD = dd; best = i; }
    }
    return best;
  }

  function labels(): Label[] {
    camera.updateMatrixWorld();
    return labelAnchors.map((l) => {
      tmp.copy(l.v).project(camera);
      return { text: l.text, gap: l.gap, side: l.side, x: (tmp.x * 0.5 + 0.5) * W, y: (-tmp.y * 0.5 + 0.5) * H };
    });
  }

  let mx = 0, my = 0;
  function render(time: number, state: { ab: number; bc: number; fade: number; hover: number }) {
    uniforms.uTime.value = time;
    uniforms.uAB.value = state.ab;
    uniforms.uBC.value = state.bc;
    uniforms.uFade.value = state.fade;
    uniforms.uHover.value = state.hover;
    // 滑鼠視差：只在雲的階段明顯
    const par = (1 - state.ab) * 2.2;
    camera.position.x += (mx * par - camera.position.x) * 0.04;
    camera.position.y += (-my * par - camera.position.y) * 0.04;
    camera.lookAt(0, 0, 0);
    renderer.render(scene, camera);
  }

  return {
    resize, render, pick, labels,
    pointer(nx: number, ny: number) { mx = nx; my = ny; },
    get portrait() { return portrait; },
    dispose() { geo.dispose(); mat.dispose(); renderer.dispose(); },
  };
}
