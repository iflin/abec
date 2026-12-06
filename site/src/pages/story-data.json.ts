// 首頁粒子故事用的精簡資料：每一篇發表一筆（年份、形式、分類群、id、題目），
// 以及各分類群的摘要（篇數、最常研究的物種）。
import { presentations } from "../lib/data";
import { TAXA, TAXA_ORDER, TOPICS, TOPIC_ORDER } from "../lib/taxa";
import { network } from "../lib/people";

const TYPE_CODE = { oral: 0, poster: 1, keynote: 2, unknown: 3 } as const;

export function GET() {
  const ps = [...presentations()].sort(
    (a, b) => a.year - b.year || TYPE_CODE[a.type] - TYPE_CODE[b.type] || a.id.localeCompare(b.id),
  );
  const years = [...new Set(ps.map((p) => p.year))];
  const taxa = TAXA_ORDER.map((key) => {
    const list = ps.filter((p) => p.taxa_primary === key);
    const sp = new Map<string, number>();
    for (const p of list) for (const s of p.species) sp.set(s, (sp.get(s) ?? 0) + 1);
    const top = [...sp.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([s]) => s);
    return { key, name: TAXA[key], count: list.length, top };
  });
  const net = network();
  const body = {
    years,
    // 平行陣列，比物件陣列小很多
    y: ps.map((p) => years.indexOf(p.year)),
    t: ps.map((p) => TYPE_CODE[p.type]),
    x: ps.map((p) => (p.taxa_primary ? TAXA_ORDER.indexOf(p.taxa_primary) : -1)),
    k: ps.map((p) => (p.topic ? TOPIC_ORDER.indexOf(p.topic) : -1)),
    topics: TOPIC_ORDER.map((t) => TOPICS[t]),
    id: ps.map((p) => p.id),
    title: ps.map((p) => p.title),
    taxa,
    // 合作網路（第 3 章）：節點、連線，以及每篇發表所屬節點
    net: { nodes: net.nodes, edges: net.edges, r: net.r },
    n: ps.map((p) => net.paperNode.get(p.id) ?? -1),
  };
  return new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
}
