// 合作關係圖頁（pages/people/network.astro）的三張靜態圖：合作矩陣、世代弧線圖、合作風格。
// 只在建置時執行；涵蓋全部年份，不受網路圖的篩選影響。
// 「合作」= 兩人同時列名在同一篇發表的作者中（依 pipeline 合併後的研究者 id，與網路圖相同）。
import { presentations } from "./data";
import { people, type Person } from "./people";

type Pair = { n: number; y0: number; y1: number };
const key = (a: string, b: string) => (a < b ? `${a}|${b}` : `${b}|${a}`);

let _pairs: Map<string, Pair> | null = null;
let _co: Map<string, Map<string, number>> | null = null;
/** 兩兩共同發表篇數（含最早、最晚一次的年份）與每人的合作者（合作者 id → 共同篇數）；全部作者都算，含只發表 1 篇的人 */
function build() {
  if (_pairs && _co) return { pairs: _pairs, co: _co };
  const pairs = new Map<string, Pair>(), co = new Map<string, Map<string, number>>();
  for (const p of presentations()) {
    const ids = [...new Set(p.authors.map((a) => a.pid).filter((x): x is string => !!x))];
    for (let i = 0; i < ids.length; i++) {
      let m = co.get(ids[i]);
      if (!m) co.set(ids[i], (m = new Map()));
      for (let j = 0; j < ids.length; j++) if (j !== i) m.set(ids[j], (m.get(ids[j]) ?? 0) + 1);
      for (let j = i + 1; j < ids.length; j++) {
        const k = key(ids[i], ids[j]), cur = pairs.get(k);
        if (cur) { cur.n++; cur.y0 = Math.min(cur.y0, p.year); cur.y1 = Math.max(cur.y1, p.year); }
        else pairs.set(k, { n: 1, y0: p.year, y1: p.year });
      }
    }
  }
  _pairs = pairs; _co = co;
  return { pairs, co };
}
const pairOf = (a: string, b: string) => build().pairs.get(key(a, b));
/** 發表篇數由多到少（同篇數依第一次參加年份、再依 id，結果穩定） */
const ranked = () => [...people()].sort((a, b) => b.count - a.count || a.first - b.first || a.id.localeCompare(b.id));
export const span = (a: number, b: number) => (a === b ? `${a}` : `${a}–${b}`);
/** 資料涵蓋的年份範圍（例如「1993–2026」） */
export const yearSpan = () => { const ys = presentations().map((p) => p.year); return span(Math.min(...ys), Math.max(...ys)); };
export const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0);

// ---- 文字排版小工具（SVG 文字沒有自動排版，寬度用估計值） ----
const CJK = /^[㐀-鿿豈-﫿]+$/;
/** 估計文字寬度：中日韓字 1em，其他字 0.58em */
export const textW = (s: string, fs: number) => [...s].reduce((w, ch) => w + (/[⺀-￿]/.test(ch) ? 1 : 0.58), 0) * fs;
/**
 * 直排姓名：全是中文字時逐字往下排（以 x、y 清單定位每個字，各瀏覽器都支援）；
 * 有英文字母的姓名改成整串順時針旋轉 90 度（字身在基線右側，所以基線往左移 0.4 字高才會置中）。top 為第一個字的頂端，回傳文字元素的屬性與佔用高度。
 */
export function vname(name: string, x: number, top: number, fs: number) {
  const chars = [...name];
  if (CJK.test(name)) {
    const lh = fs * 1.08;
    return { attrs: { x: chars.map(() => x.toFixed(1)).join(" "), y: chars.map((_, i) => (top + fs * 0.88 + i * lh).toFixed(1)).join(" "), "text-anchor": "middle" }, h: chars.length * lh };
  }
  return { attrs: { x: 0, y: 0, transform: `translate(${(x - fs * 0.4).toFixed(1)} ${top.toFixed(1)}) rotate(90)`, "text-anchor": "start" }, h: textW(name, fs) };
}

// =====================================================================================
// 1. 合作矩陣：發表最多的 N 位研究者兩兩之間的共同發表篇數
// =====================================================================================
export type MatrixView = {
  people: Person[];
  /** 非對角線上有共同發表的格子（上下三角都有）：列、欄、篇數、年份 */
  cells: { r: number; c: number; n: number; years: string }[];
  max: number;
  /** 兩兩配對的組數、曾共同發表的組數、共同發表 2 篇以上的組數 */
  pairs: number; linked: number; linked2: number;
  /** 與圖中其他人都沒有共同發表的人數 */
  isolated: number;
  /** 與圖中最多人合作過的人 */
  hub: { p: Person; k: number } | null;
  strongest: { a: Person; b: Person; n: number; years: string } | null;
};

/**
 * 排序方式（讓同一個研究群在矩陣上排成一塊）：平均連結法（average linkage）的階層式分群。
 * 兩人的相似度 = 直接合作（log(1 + 共同篇數)，以圖中最大值正規化到 0–1）
 *              + 0.5 × 間接合作（兩人合作者名單的餘弦相似度，合作者以 log(1 + 篇數) 加權——共用學生或同事的人也會靠近）。
 * 每次合併平均相似度最高的兩群；合併時從四種首尾接法中選「接縫兩端最相似」的一種，群內相近的人就排在一起。
 * 相似度都是 0（彼此沒有直接或間接合作）時停止，剩下的群依人數、再依篇數排列，完全獨立的人放在最後。
 */
export function matrixView(N = 40): MatrixView {
  const top = ranked().slice(0, N);
  const { co } = build();
  const n = top.length;
  const W = top.map((a) => top.map((b) => (a === b ? 0 : pairOf(a.id, b.id)?.n ?? 0)));
  const maxW = Math.max(1, ...W.flat());
  const ids = new Set(top.map((p) => p.id));
  // 合作者向量（log 加權）；排除圖中的人本身，間接合作只看「共同的第三人」
  const vec = top.map((p) => {
    const m = new Map<string, number>();
    for (const [k, w] of co.get(p.id) ?? []) if (!ids.has(k)) m.set(k, Math.log1p(w));
    return m;
  });
  const norm = vec.map((m) => Math.sqrt([...m.values()].reduce((s, v) => s + v * v, 0)) || 1);
  const sim = top.map((_, i) => top.map((_, j) => {
    if (i === j) return 0;
    let dot = 0;
    const [a, b] = vec[i].size < vec[j].size ? [vec[i], vec[j]] : [vec[j], vec[i]];
    for (const [k, v] of a) { const u = b.get(k); if (u) dot += v * u; }
    return Math.log1p(W[i][j]) / Math.log1p(maxW) + 0.5 * dot / (norm[i] * norm[j]);
  }));
  let clusters = top.map((_, i) => [i]);
  const avg = (A: number[], B: number[]) => { let s = 0; for (const a of A) for (const b of B) s += sim[a][b]; return s / (A.length * B.length); };
  for (;;) {
    let best = 0, bi = -1, bj = -1;
    for (let i = 0; i < clusters.length; i++) for (let j = i + 1; j < clusters.length; j++) {
      const s = avg(clusters[i], clusters[j]);
      if (s > best + 1e-12) { best = s; bi = i; bj = j; }
    }
    if (bi < 0) break;
    const A = clusters[bi], B = clusters[bj], rA = [...A].reverse(), rB = [...B].reverse();
    const options = [[...A, ...B], [...A, ...rB], [...rA, ...B], [...rA, ...rB]];
    const seam = (o: number[]) => sim[o[A.length - 1]][o[A.length]];
    const merged = options.reduce((x, y) => (seam(y) > seam(x) + 1e-12 ? y : x));
    clusters = clusters.filter((_, k) => k !== bi && k !== bj);
    clusters.push(merged);
  }
  const total = (c: number[]) => c.reduce((s, i) => s + top[i].count, 0);
  clusters.sort((a, b) => b.length - a.length || total(b) - total(a));
  const order = clusters.flat();
  const ppl = order.map((i) => top[i]);
  const cells: MatrixView["cells"] = [];
  let strongest: MatrixView["strongest"] = null;
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
    if (r === c) continue;
    const p = pairOf(ppl[r].id, ppl[c].id);
    if (!p) continue;
    const years = span(p.y0, p.y1);
    cells.push({ r, c, n: p.n, years });
    if (r < c && (!strongest || p.n > strongest.n)) strongest = { a: ppl[r], b: ppl[c], n: p.n, years };
  }
  const deg = ppl.map((_, i) => cells.filter((x) => x.r === i).length);
  const h = deg.reduce((b, d, i) => (d > deg[b] ? i : b), 0);
  return {
    people: ppl, cells, max: maxW, strongest,
    pairs: (n * (n - 1)) / 2, linked: cells.length / 2, linked2: cells.filter((x) => x.n >= 2).length / 2,
    isolated: deg.filter((d) => d === 0).length,
    hub: deg[h] ? { p: ppl[h], k: deg[h] } : null,
  };
}

// =====================================================================================
// 2. 世代弧線圖：發表最多的 N 位研究者，依第一次參加的年份排在橫軸上，弧線連起共同發表 minPair 篇以上的兩人
// =====================================================================================
export type ArcGap = 0 | 1 | 2;
/** 第一次參加年份的差距分成三級：同世代（0–4 年）、相差 5–9 年、跨世代（10 年以上） */
export const gapClass = (g: number): ArcGap => (g >= 10 ? 2 : g >= 5 ? 1 : 0);
export type ArcView = {
  people: Person[];
  arcs: { a: number; b: number; n: number; years: string; gap: number; cls: ArcGap }[];
  max: number;
  minPair: number;
  firstYear: number;
  cross: number;
  strongestCross: { a: Person; b: Person; n: number; gap: number } | null;
};
export function arcView(N = 60, minPair = 2): ArcView {
  const ppl = ranked().slice(0, N).sort((a, b) => a.first - b.first || b.count - a.count || a.id.localeCompare(b.id));
  const arcs: ArcView["arcs"] = [];
  for (let a = 0; a < ppl.length; a++) for (let b = a + 1; b < ppl.length; b++) {
    const p = pairOf(ppl[a].id, ppl[b].id);
    if (!p || p.n < minPair) continue;
    const gap = Math.abs(ppl[a].first - ppl[b].first);
    arcs.push({ a, b, n: p.n, years: span(p.y0, p.y1), gap, cls: gapClass(gap) });
  }
  arcs.sort((x, y) => x.n - y.n); // 細的先畫，粗的疊在上面
  const crossArcs = arcs.filter((x) => x.cls === 2);
  const sc = crossArcs.reduce<ArcView["arcs"][number] | null>((m, x) => (!m || x.n > m.n ? x : m), null);
  return {
    people: ppl, arcs, max: Math.max(1, ...arcs.map((x) => x.n)), minPair,
    firstYear: Math.min(...presentations().map((p) => p.year)),
    cross: crossArcs.length,
    strongestCross: sc ? { a: ppl[sc.a], b: ppl[sc.b], n: sc.n, gap: sc.gap } : null,
  };
}

// =====================================================================================
// 3. 合作風格：發表篇數 × 不同合作者人數（發表 minPapers 篇以上的研究者）
// =====================================================================================
export type StylePoint = { p: Person; papers: number; co: number; ratio: number };
export type StyleView = {
  points: StylePoint[];
  /** 合作者人數 ÷ 篇數 的四分位數 */
  q1: number; median: number; q3: number;
  minPapers: number;
  /** 要標出姓名的離群者 */
  labeled: Set<string>;
  broad: StylePoint | null;   // 發表 bigPapers 篇以上、倍數最高
  steady: StylePoint | null;  // 發表 bigPapers 篇以上、倍數最低
  bigPapers: number;
};
export function styleView(minPapers = 5, bigPapers = 20): StyleView {
  const { co } = build();
  const points = ranked().filter((p) => p.count >= minPapers).map((p) => {
    const c = co.get(p.id)?.size ?? 0;
    return { p, papers: p.count, co: c, ratio: c / p.count };
  });
  const rs = points.map((x) => x.ratio).sort((a, b) => a - b);
  const q = (t: number) => rs[Math.min(rs.length - 1, Math.floor((rs.length - 1) * t))] ?? 0;
  const big = points.filter((x) => x.papers >= bigPapers);
  const byRatio = [...big].sort((a, b) => b.ratio - a.ratio);
  const mid = points.filter((x) => x.papers >= 10).sort((a, b) => b.ratio - a.ratio);
  const labeled = new Set<string>([
    ...points.slice(0, 3).map((x) => x.p.id),                                   // 發表最多
    ...[...points].sort((a, b) => b.co - a.co).slice(0, 3).map((x) => x.p.id),  // 合作者最多
    ...mid.slice(0, 3).map((x) => x.p.id),                                      // 發表 10 篇以上、合作者倍數最高
    ...byRatio.slice(-2).map((x) => x.p.id),                                    // 發表 20 篇以上、倍數最低
  ]);
  return { points, q1: q(0.25), median: q(0.5), q3: q(0.75), minPapers, labeled,
    broad: byRatio[0] ?? null, steady: byRatio[byRatio.length - 1] ?? null, bigPapers };
}
