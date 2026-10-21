// 研究單位（pipeline/abec/institutions.py 產生的 data/institutions.json）、機構合作網絡、機構與研究者的關聯。只在建置時執行。
import fs from "node:fs";
import path from "node:path";
import { presentations, type Presentation } from "./data";
import { forceLayout, type Edge } from "./layout";

export type Institution = {
  id: string;
  name: string;
  type: string;
  count: number;
  first: number;
  last: number;
  years: number;
  depts: [string, number][];
  papers: string[];
};
export const INST_TYPES = ["大學", "研究機構", "政府機關", "博物館與動物園", "民間團體", "企業", "中小學", "國外", "其他"];
/** 有個別頁面的門檻 */
export const INST_PAGE_MIN = 3;

type P = Presentation & { institutions?: string[] };

let _i: Institution[] | null = null;
export const institutions = () =>
  (_i ??= JSON.parse(fs.readFileSync(path.resolve(process.cwd(), "../data/institutions.json"), "utf-8")) as Institution[]);
let _byId: Map<string, Institution> | null = null;
export const instById = (id: string) => (_byId ??= new Map(institutions().map((x) => [x.id, x]))).get(id);
export const instHasPage = (id: string) => (instById(id)?.count ?? 0) >= INST_PAGE_MIN;
export const paperInstitutions = (p: Presentation) => ((p as P).institutions ?? []).map(instById).filter(Boolean) as Institution[];

/** 機構之間的共同發表次數（同一篇出現兩個機構即算一次合作） */
let _pairs: Map<string, number> | null = null;
function pairs() {
  if (_pairs) return _pairs;
  _pairs = new Map();
  for (const p of presentations() as P[]) {
    const ids = p.institutions ?? [];
    for (let a = 0; a < ids.length; a++) for (let b = a + 1; b < ids.length; b++) {
      const k = ids[a] < ids[b] ? `${ids[a]}|${ids[b]}` : `${ids[b]}|${ids[a]}`;
      _pairs.set(k, (_pairs.get(k) ?? 0) + 1);
    }
  }
  return _pairs;
}
export function partners(id: string): [Institution, number][] {
  const out: [Institution, number][] = [];
  for (const [k, n] of pairs()) {
    const [a, b] = k.split("|");
    if (a === id || b === id) { const o = instById(a === id ? b : a); if (o) out.push([o, n]); }
  }
  return out.sort((x, y) => y[1] - x[1]);
}

/** 某機構的研究者：作者有逐筆單位編號時依編號判斷，否則（只有單一機構的篇）全部作者都算 */
export function instPeople(id: string): [string, string, number][] {
  const m = new Map<string, { name: string; n: number }>();
  const inst = instById(id);
  if (!inst) return [];
  const set = new Set(inst.papers);
  for (const p of presentations() as P[]) {
    if (!set.has(p.id)) continue;
    const ids = p.institutions ?? [];
    const affs = p.affiliations ?? [];
    for (const a of p.authors) {
      if (!a.pid) continue;
      let belongs = ids.length === 1;
      if (!belongs && a.affil?.length && affs.length) {
        // 作者的單位編號（1 起算）對應到 affiliations，再看那個單位文字是否屬於本機構：以機構名稱的前兩字粗略比對
        belongs = a.affil.some((k) => (affs[k - 1] ?? "").includes(inst.name.replace(/（.*$/, "").slice(0, 2)));
      }
      if (!belongs) continue;
      const e = m.get(a.pid) ?? { name: a.name, n: 0 };
      e.n++;
      m.set(a.pid, e);
    }
  }
  return [...m.entries()].map(([pid, e]) => [pid, e.name, e.n] as [string, string, number]).sort((a, b) => b[2] - a[2]);
}

export type InstNetwork = { nodes: { id: string; name: string; type: string; count: number; x: number; y: number }[]; edges: Edge[] };
/** 機構合作網絡：篇數前 NODE_N 名的機構（不含「國外機構」），共同發表 EDGE_MIN 篇以上連線 */
export function instNetwork(NODE_N = 45, EDGE_MIN = 4): InstNetwork {
  const top = institutions().filter((x) => x.type !== "國外").slice(0, NODE_N);
  const pick = new Set(top.map((x) => x.id));
  const raw: [string, string, number][] = [];
  for (const [k, n] of pairs()) {
    const [a, b] = k.split("|");
    if (pick.has(a) && pick.has(b) && n >= EDGE_MIN) raw.push([a, b, n]);
  }
  // 只畫至少有一條連線的機構（孤立點會被斥力推到邊緣、把核心擠成一團）
  const linked = new Set(raw.flatMap(([a, b]) => [a, b]));
  const nodes = top.filter((x) => linked.has(x.id));
  const idx = new Map(nodes.map((x, i) => [x.id, i]));
  const edges: Edge[] = raw.map(([a, b, n]) => [idx.get(a)!, idx.get(b)!, n]);
  // 佈局時把權重壓平（大學之間動輒上百篇，會把所有點拉在一起）
  const { x, y } = forceLayout(nodes.length, edges.map(([i, j, w]) => [i, j, Math.min(w, 6)] as Edge), { gravity: 0.25, spread: 0.5, seed: 11 });
  return { nodes: nodes.map((d, i) => ({ id: d.id, name: d.name, type: d.type, count: d.count, x: x[i], y: y[i] })), edges };
}

/** 機構短名（網絡圖標籤用） */
export const shortName = (name: string) =>
  name.replace(/（.*?）/g, "").replace(/^農業部(?!（)/, "").replace(/^國立/, "");

/** 單位文字（例如研究者頁的「常見單位」）→ 有個別頁面的機構：取名稱出現在文字中的最長者 */
let _named: Institution[] | null = null;
export function instByText(text: string): Institution | undefined {
  _named ??= institutions().filter((x) => x.count >= INST_PAGE_MIN).sort((a, b) => b.name.length - a.name.length);
  const t = text.replace(/台/g, "臺");
  return _named.find((x) => x.name.length >= 3 && t.includes(x.name.replace(/（.*$/, "").replace(/台/g, "臺")));
}
