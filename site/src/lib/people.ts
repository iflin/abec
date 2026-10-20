// 研究者資料（pipeline 產生的 data/people.json）與合作網絡佈局。只在建置時執行。
import fs from "node:fs";
import path from "node:path";
import { presentations } from "./data";

export type Person = {
  id: string;
  name: string;
  name_en: string | null;
  aliases: string[];
  count: number;
  first: number;
  last: number;
  papers: string[];
  coauthors: [string, number][];
  taxa: [string, number][];
  topics: [string, number][];
  affiliations: string[];
};

/** 有個人頁的門檻：發表 2 篇以上（只發表 1 篇的作者在單篇頁上不連結）。 */
export const PAGE_MIN = 2;

let _p: Person[] | null = null;
export const people = () =>
  (_p ??= JSON.parse(fs.readFileSync(path.resolve(process.cwd(), "../data/people.json"), "utf-8")) as Person[]);
let _byId: Map<string, Person> | null = null;
export const personById = (id: string) => (_byId ??= new Map(people().map((p) => [p.id, p]))).get(id);
export const hasPage = (id?: string) => !!id && (personById(id)?.count ?? 0) >= PAGE_MIN;

/** 合作網絡：發表 NODE_MIN 篇以上的研究者為節點，共同發表 EDGE_MIN 篇以上為連線。 */
const NODE_MIN = 10;
const EDGE_MIN = 2;

export type Network = {
  nodes: { id: string; name: string; count: number; x: number; y: number }[];
  edges: [number, number, number][];
  /** 每篇發表歸屬的節點（該篇作者中發表數最多、且是節點的研究者）；-1 為不屬於任何節點。 */
  paperNode: Map<string, number>;
};

let _net: Network | null = null;
export function network(): Network {
  if (_net) return _net;
  const nodes = people().filter((p) => p.count >= NODE_MIN);
  const index = new Map(nodes.map((p, i) => [p.id, i]));
  const edges: [number, number, number][] = [];
  nodes.forEach((p, i) => {
    for (const [cid, w] of p.coauthors) {
      const j = index.get(cid);
      if (j !== undefined && j > i && w >= EDGE_MIN) edges.push([i, j, w]);
    }
  });

  // 力導向佈局（Fruchterman–Reingold），固定亂數種子，每次建置結果相同
  let seed = 7;
  const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const n = nodes.length;
  const x = new Float64Array(n).map(() => rand() * 2 - 1);
  const y = new Float64Array(n).map(() => rand() * 2 - 1);
  const k = Math.sqrt(4 / n);
  let temp = 0.2;
  for (let it = 0; it < 500; it++) {
    const dx = new Float64Array(n), dy = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const ddx = x[i] - x[j], ddy = y[i] - y[j];
        const d2 = ddx * ddx + ddy * ddy + 1e-6;
        const f = (k * k) / d2;
        dx[i] += ddx * f; dy[i] += ddy * f; dx[j] -= ddx * f; dy[j] -= ddy * f;
      }
    }
    for (const [i, j, w] of edges) {
      const ddx = x[i] - x[j], ddy = y[i] - y[j];
      const d = Math.sqrt(ddx * ddx + ddy * ddy) + 1e-6;
      const f = (d * Math.log2(1 + w)) / k;
      dx[i] -= (ddx / d) * f; dy[i] -= (ddy / d) * f; dx[j] += (ddx / d) * f; dy[j] += (ddy / d) * f;
    }
    for (let i = 0; i < n; i++) {
      // 向中心的弱引力，避免孤立節點飄走
      dx[i] -= x[i] * 0.6; dy[i] -= y[i] * 0.6;
      const d = Math.sqrt(dx[i] * dx[i] + dy[i] * dy[i]) + 1e-9;
      x[i] += (dx[i] / d) * Math.min(d, temp);
      y[i] += (dy[i] / d) * Math.min(d, temp);
    }
    temp *= 0.992;
  }
  // 中心區通常很擁擠：以 r^0.65 的徑向轉換把中心展開、外圈收近
  for (let i = 0; i < n; i++) {
    const r = Math.hypot(x[i], y[i]) + 1e-9, r2 = Math.pow(r, 0.65);
    x[i] *= r2 / r; y[i] *= r2 / r;
  }
  // 正規化到 [-1, 1]
  const mx = Math.max(...x.map(Math.abs)), my = Math.max(...y.map(Math.abs));
  const s = 1 / Math.max(mx, my);

  const paperNode = new Map<string, number>();
  for (const p of presentations()) {
    let best = -1, bestCount = 0;
    for (const a of p.authors) {
      const i = a.pid ? index.get(a.pid) : undefined;
      if (i !== undefined && nodes[i].count > bestCount) { best = i; bestCount = nodes[i].count; }
    }
    paperNode.set(p.id, best);
  }
  _net = {
    nodes: nodes.map((p, i) => ({ id: p.id, name: p.name, count: p.count, x: +(x[i] * s).toFixed(4), y: +(y[i] * s).toFixed(4) })),
    edges,
    paperNode,
  };
  return _net;
}
