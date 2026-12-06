// 研究者資料（pipeline 產生的 data/people.json）與合作網路佈局。只在建置時執行。
import fs from "node:fs";
import path from "node:path";
import { presentations } from "./data";
import { networkLayout } from "./layout";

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

/** 合作網路：發表 NODE_MIN 篇以上的研究者為節點，共同發表 EDGE_MIN 篇以上為連線。 */
const NODE_MIN = 10;
const EDGE_MIN = 2;
/** 節點半徑（正規化座標，發表 10 篇時）：佈局時用來避免重疊，首頁第 3 章用同一個大小畫光點團 */
const NODE_R = 0.016;

export type Network = {
  nodes: { id: string; name: string; count: number; x: number; y: number }[];
  edges: [number, number, number][];
  /** 發表 10 篇的節點半徑（正規化座標）；半徑 = r × √(篇數 / 10) */
  r: number;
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

  const { x, y, scale } = networkLayout(nodes.length, edges, nodes.map((p) => NODE_R * Math.sqrt(p.count / 10)));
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
    nodes: nodes.map((p, i) => ({ id: p.id, name: p.name, count: p.count, x: x[i], y: y[i] })),
    edges,
    r: +(NODE_R * scale).toFixed(5),
    paperNode,
  };
  return _net;
}
