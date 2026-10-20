// 首頁粒子故事用的精簡資料：每一篇發表一筆（年份、形式、id、題目）。
import { presentations } from "../lib/data";

const TYPE_CODE = { oral: 0, poster: 1, keynote: 2, unknown: 3 } as const;

export function GET() {
  const ps = [...presentations()].sort(
    (a, b) => a.year - b.year || TYPE_CODE[a.type] - TYPE_CODE[b.type] || a.id.localeCompare(b.id),
  );
  const years = [...new Set(ps.map((p) => p.year))];
  const body = {
    years,
    // 平行陣列，比物件陣列小很多
    y: ps.map((p) => years.indexOf(p.year)),
    t: ps.map((p) => TYPE_CODE[p.type]),
    id: ps.map((p) => p.id),
    title: ps.map((p) => p.title),
  };
  return new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
}
