// 互動合作關係圖的資料：發表 2 篇以上的研究者（都有個人頁）與他們之間的共同發表。
// 佈局在建置時算好；瀏覽器只負責繪製與篩選（src/lib/explorer.ts）。
// 資料檔（pages/people/network.json.ts）與關係圖頁（pages/people/network.astro）共用這裡的結果：
// 頁面用內容雜湊當網址版本（?v=），資料檔就能長期快取，內容改變時網址跟著變。
import { createHash } from "node:crypto";
import { presentations } from "./data";
import { people, PAGE_MIN } from "./people";
import { TAXA_ORDER } from "./taxa";
import { forceLayout, separate, type Edge } from "./layout";

let _json: string | null = null;
/** 關係圖資料（JSON 字串）；建置時只算一次 */
export function networkJson(): string {
  if (_json) return _json;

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
  // 佈局：力導向（forceLayout）保留合作圈的結構，再把重疊的點推開（separate）。
  // 與首頁第 3 章相同的原則：點不重疊、合作篇數愈多靠得愈近——這裡把合作篇數取 1.5 次方（上限 8 篇）加大強弱關係的距離差。
  // （第 3 章的 networkLayout 適合約 300 個節點；這裡約 3,000 位、上萬條連線，用它反而會把密切的合作者拆散。）
  const R = 0.003; // 發表 2 篇的節點半徑（正規化座標）；半徑 = R × √(篇數 / 2)
  const { x, y } = forceLayout(nodes.length, edges.map(([i, j, w]) => [i, j, Math.min(w, 8) ** 1.5] as Edge),
    { iterations: 400, gravity: 0.5, spread: 0.6, seed: 3 });
  const radius = nodes.map((p) => R * Math.sqrt(p.count / 2));
  separate(x, y, radius);
  // 推開後可能超出 [-1, 1]：位置與半徑一起等比縮回（等比縮放不會產生重疊）
  const m = Math.max(1, ...x.map((v, i) => Math.abs(v) + radius[i]), ...y.map((v, i) => Math.abs(v) + radius[i]));
  for (let i = 0; i < x.length; i++) { x[i] = +(x[i] / m).toFixed(4); y[i] = +(y[i] / m).toFixed(4); }
  const scale = 1 / m;
  const taxIdx = new Map(TAXA_ORDER.map((t, i) => [t, i]));
  const body = {
    years,
    taxa: TAXA_ORDER,
    // 佈局時的節點半徑（正規化座標，發表 2 篇時）：畫圓不超過這個大小就不會重疊
    r: +(R * scale).toFixed(5),
    // [id, 姓名, 篇數, 第一年索引, 最後一年索引, 主要分類群索引(-1 無), x, y]
    nodes: nodes.map((p, i) => [p.id, p.name, p.count, yi.get(p.first)!, yi.get(p.last)!, taxIdx.get(p.taxa[0]?.[0] ?? "") ?? -1, x[i], y[i]]),
    // [i, j, 次數, 最早年份索引, 最晚年份索引]
    edges,
  };
  _json = JSON.stringify(body);
  return _json;
}
/** 資料內容的短雜湊，用在資料檔網址（?v=） */
export const networkVersion = () => createHash("sha256").update(networkJson()).digest("hex").slice(0, 10);
