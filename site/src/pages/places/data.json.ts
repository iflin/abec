// 研究地點地圖點選時才載入的發表清單：{ 地點名稱: [[id, 年份, 題目], …] }
import { presentations } from "../../lib/data";
import { places } from "../../lib/places";

export function GET() {
  const byId = new Map(presentations().map((p) => [p.id, p]));
  const out: Record<string, [string, number, string][]> = {};
  for (const pl of places()) {
    out[pl.name] = pl.ids.map((id) => byId.get(id)).filter(Boolean).map((p) => [p!.id, p!.year, p!.title]);
  }
  return new Response(JSON.stringify(out), { headers: { "Content-Type": "application/json" } });
}
