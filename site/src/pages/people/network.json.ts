// 互動合作關係圖的資料：發表 2 篇以上的研究者（都有個人頁）與他們之間的共同發表。
// 佈局在建置時算好；瀏覽器只負責繪製與篩選（src/lib/explorer.ts）。
import { presentations } from "../../lib/data";
import { people, PAGE_MIN } from "../../lib/people";
import { TAXA_ORDER } from "../../lib/taxa";
import { forceLayout, type Edge } from "../../lib/layout";

export function GET() {
  const nodes = people().filter((p) => p.count >= PAGE_MIN);
  const idx = new Map(nodes.map((p, i) => [p.id, i]));
  const years = [...new Set(presentations().map((p) => p.year))].sort((a, b) => a - b);
  const yi = new Map(years.map((y, i) => [y, i]));
  // 連線：同一篇的作者兩兩相連；記錄次數與最早、最晚一次合作的年份
  const e = new Map<string, [number, number, number, number, number]>();
  for (const p of presentations()) {
    const ids = [...new Set(p.authors.map((a) => (a.pid ? idx.get(a.pid) : undefined)).filter((i): i is number => i !== undefined))];
    for (let a = 0; a < ids.length; a++) for (let b = a + 1; b < ids.length; b++) {
      const [i, j] = ids[a] < ids[b] ? [ids[a], ids[b]] : [ids[b], ids[a]];
      const k = `${i},${j}`, y = yi.get(p.year)!;
      const cur = e.get(k);
      if (cur) { cur[2]++; cur[3] = Math.min(cur[3], y); cur[4] = Math.max(cur[4], y); } else e.set(k, [i, j, 1, y, y]);
    }
  }
  const edges = [...e.values()];
  const { x, y } = forceLayout(nodes.length, edges.map(([i, j, w]) => [i, j, Math.min(w, 5)] as Edge), { iterations: 400, gravity: 0.5, spread: 0.6, seed: 3 });
  const taxIdx = new Map(TAXA_ORDER.map((t, i) => [t, i]));
  const body = {
    years,
    taxa: TAXA_ORDER,
    // [id, 姓名, 篇數, 第一年索引, 最後一年索引, 主要分類群索引(-1 無), x, y]
    nodes: nodes.map((p, i) => [p.id, p.name, p.count, yi.get(p.first)!, yi.get(p.last)!, taxIdx.get(p.taxa[0]?.[0] ?? "") ?? -1, x[i], y[i]]),
    // [i, j, 次數, 最早年份索引, 最晚年份索引]
    edges,
  };
  return new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
}
