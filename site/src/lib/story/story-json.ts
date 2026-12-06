// 首頁粒子故事的資料（story-data.json）與題目（story-titles.json）：建置時各算一次。
// 首頁用內容雜湊當網址版本（?v=），兩個檔案可以長期快取；資料更新時網址跟著變，
// 瀏覽器與 Cloudflare 不會再拿到舊版（2026-12：分類群修正後，快取的舊資料仍把紅紋沫蟬列在微生物）。
import { createHash } from "node:crypto";
import { storyOrder, TYPE_CODE } from "./order";
import { TAXA, TAXA_ORDER, TOPICS, TOPIC_ORDER } from "../taxa";
import { network } from "../people";
import { topSpecies } from "../species";

const hash = (s: string) => createHash("sha256").update(s).digest("hex").slice(0, 10);

let _data: string | null = null;
/** 精簡資料：每一篇發表一筆（年份、形式、分類群、主題、id）與各分類群摘要、合作網路 */
export function storyDataJson(): string {
  if (_data) return _data;

  const ps = storyOrder();
  const years = [...new Set(ps.map((p) => p.year))];
  const taxa = TAXA_ORDER.map((key) => {
    const list = ps.filter((p) => p.taxa_primary === key);
    const top = topSpecies(list.map((p) => p.id), 3);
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
    taxa,
    // 合作網路（第 2 章）：節點、連線，以及每篇發表所屬節點
    net: { nodes: net.nodes, edges: net.edges, r: net.r },
    n: ps.map((p) => net.paperNode.get(p.id) ?? -1),
  };
  _data = JSON.stringify(body);
  return _data;
}

let _titles: string | null = null;
/** 題目（與 storyDataJson 同一順序）；滑過光點時的提示框才用到，首頁晚一點才載入 */
export const storyTitlesJson = () => (_titles ??= JSON.stringify(storyOrder().map((p) => p.title)));

export const storyDataVersion = () => hash(storyDataJson());
export const storyTitlesVersion = () => hash(storyTitlesJson());
