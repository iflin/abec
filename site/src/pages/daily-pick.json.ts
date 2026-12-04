// 首頁「今天的隨機標本」：建置時先排好前後一年多每一天的那一篇（id、題目、年份），
// 首頁只下載這個小檔（約 30 KB），不必為了一個題目抓整份 story-data.json。
// 選法與舊版相同：第 day 天選第 (day × 2654435761) mod n 篇（排序同 story-data.json）。
import { presentations } from "../lib/data";

const TYPE_CODE = { oral: 0, poster: 1, keynote: 2, unknown: 3 } as const;

export function GET() {
  const ps = [...presentations()].sort(
    (a, b) => a.year - b.year || TYPE_CODE[a.type] - TYPE_CODE[b.type] || a.id.localeCompare(b.id),
  );
  const today = Math.floor(Date.now() / 86400000);
  const from = today - 7; // 建置後一週內的舊快取也找得到
  const days: [string, string, number][] = [];
  for (let d = from; d < today + 400; d++) {
    const p = ps[Number((BigInt(d) * 2654435761n) % BigInt(ps.length))];
    days.push([p.id, p.title, p.year]);
  }
  return new Response(JSON.stringify({ from, days }), { headers: { "Content-Type": "application/json" } });
}
