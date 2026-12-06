// 研究單位頁「誰和誰一起做研究」的各種合作圖共用的資料計算（只在建置時執行）。
// 合作的定義與 lib/institutions.ts 的機構網路相同：同一篇發表出現兩個機構即算兩者共同發表一次。
import { presentations, type Presentation } from "../../lib/data";
import { institutions, instHasPage, shortName, type Institution } from "../../lib/institutions";

type P = Presentation & { institutions?: string[] };

/** 機構類型 → 三種顏色（與網路圖相同）：u＝大學（螢光綠）、r＝研究機構與政府機關（琥珀）、o＝其他（淡綠灰） */
export const TYPE_CLASS: Record<string, string> = { 大學: "u", 研究機構: "r", 政府機關: "r", 博物館與動物園: "o", 民間團體: "o", 企業: "o", 中小學: "o", 國外: "o", 其他: "o" };
export const typeClass = (type: string) => TYPE_CLASS[type] ?? "o";
export const LEGEND: [string, string][] = [["u", "大學"], ["r", "研究機構、政府機關"], ["o", "博物館、民間團體與其他"]];

/** 圖表標籤用的常見簡稱（滑過時的資訊框仍顯示完整名稱） */
const ABBR: Record<string, string> = {
  臺灣大學: "臺大", 臺灣師範大學: "臺師大", 東海大學: "東海", 中興大學: "中興", 中央研究院: "中研院", 屏東科技大學: "屏科大",
  中山大學: "中山", 嘉義大學: "嘉大", 臺灣海洋大學: "海大", 成功大學: "成大", 東華大學: "東華", 中國文化大學: "文化",
  生物多樣性研究所: "生多所", 高雄醫學大學: "高醫", 海洋生物博物館: "海生館", 臺北市立動物園: "北市動物園",
  彰化師範大學: "彰師大", 林業試驗所: "林試所", 臺南大學: "南大", 清華大學: "清大", 嘉南藥理大學: "嘉藥",
  自然科學博物館: "科博館", 水產試驗所: "水試所", 宜蘭大學: "宜大", 高雄師範大學: "高師大", 靜宜大學: "靜宜",
  林業及自然保育署: "林保署", 觀察家生態顧問: "觀察家",
};
/** 圖表與資訊框用的名稱：去掉括號註記與「國立」等字頭；去掉後變成空字串的（例如「農業部（原農委會）」）保留主名 */
export const instLabel = (name: string) => shortName(name) || name.replace(/（.*?）/g, "");
export const abbr = (name: string) => { const s = instLabel(name); return ABBR[s] ?? s; };
export const instHref = (id: string) => (instHasPage(id) ? `institutions/${id}/` : null);

/** 篇數前 n 名的機構（不含彙整成一筆的「國外機構」，與網路圖相同） */
export const topInstitutions = (n: number) => institutions().filter((x) => x.type !== "國外").slice(0, n);

/** 一組機構兩兩之間的共同發表篇數矩陣（對角線為 0） */
export function coMatrix(list: Institution[]): number[][] {
  const idx = new Map(list.map((x, i) => [x.id, i]));
  const m = list.map(() => list.map(() => 0));
  for (const p of presentations() as P[]) {
    const ks = [...new Set((p.institutions ?? []).map((id) => idx.get(id)).filter((k): k is number => k !== undefined))];
    for (let a = 0; a < ks.length; a++) for (let b = a + 1; b < ks.length; b++) { m[ks[a]][ks[b]]++; m[ks[b]][ks[a]]++; }
  }
  return m;
}

/**
 * 矩陣的排列順序：把常一起發表的機構排在相鄰位置，方塊才會聚成看得出來的群。
 * 作法是簡單的階層式分群（平均連結法）：
 *  - 相似度用「共同發表篇數 ÷ √(兩機構各自篇數相乘)」，先扣掉規模效應（否則大學校之間的篇數永遠最多，小單位全被排到角落）；
 *  - 每次合併平均相似度最高的兩群；
 *  - 合併時試四種接法（A＋B、A＋反轉B、反轉A＋B、反轉A＋反轉B），選交界處兩個機構最相似的一種，讓相鄰的列盡量是合作夥伴。
 * 比照網路圖的位置排序也可行，但網路佈局是二維的，壓成一維後群與群會交錯；分群法直接以「相鄰」為目標，比較適合矩陣。
 */
export function clusterOrder(list: Institution[], m: number[][]): number[] {
  const n = list.length;
  const sim = m.map((row, i) => row.map((w, j) => (i === j ? 0 : w / Math.sqrt(list[i].count * list[j].count))));
  let groups: number[][] = list.map((_, i) => [i]);
  const avg = (a: number[], b: number[]) => { let s = 0; for (const i of a) for (const j of b) s += sim[i][j]; return s / (a.length * b.length); };
  while (groups.length > 1) {
    let best = -1, bi = 0, bj = 1;
    for (let i = 0; i < groups.length; i++) for (let j = i + 1; j < groups.length; j++) {
      const s = avg(groups[i], groups[j]);
      if (s > best) { best = s; bi = i; bj = j; }
    }
    const A = groups[bi], B = groups[bj];
    const rA = [...A].reverse(), rB = [...B].reverse();
    const opts = [[A, B], [A, rB], [rA, B], [rA, rB]];
    const join = opts.reduce((acc, o) => (sim[o[0][o[0].length - 1]][o[1][0]] > sim[acc[0][acc[0].length - 1]][acc[1][0]] ? o : acc));
    groups = groups.filter((_, k) => k !== bi && k !== bj);
    groups.push([...join[0], ...join[1]]);
  }
  const order = groups[0];
  // 讓篇數最多的機構那一端排在前面（左上角），比較好找
  const top = order.indexOf(0);
  return top > n / 2 ? order.reverse() : order;
}

// ---- 合作的變化（依年代） ----
/** 粗分類型（跨類型合作的組合用）：民間團體與企業併為一類；中小學與其他併為「其他」 */
const COARSE: Record<string, string> = {
  大學: "大學", 研究機構: "研究機構", 政府機關: "政府機關", 博物館與動物園: "博物館與動物園",
  民間團體: "民間團體與企業", 企業: "民間團體與企業", 國外: "國外機構", 中小學: "其他", 其他: "其他",
};
const COARSE_ORDER = ["大學", "研究機構", "政府機關", "博物館與動物園", "民間團體與企業", "國外機構", "其他"];

export type Period = {
  label: string; from: number; to: number;
  /** 有對應到機構的篇數（比例的分母） */
  n: number;
  single: number; sameType: number; crossType: number;
  pairs: Map<string, number>;
};
/** 從第一屆起每 5 年一段，統計每段：單一機構／同類型的多個機構／跨類型合作的篇數，以及各種跨類型組合的篇數 */
export function periods(width = 5): Period[] {
  const byId = new Map(institutions().map((x) => [x.id, x]));
  const ps = (presentations() as P[]).filter((p) => (p.institutions ?? []).some((id) => byId.has(id)));
  const y0 = Math.min(...presentations().map((p) => p.year));
  const bins = new Map<number, { years: Set<number>; ps: P[] }>();
  for (const p of ps) {
    const b = Math.floor((p.year - y0) / width);
    const e = bins.get(b) ?? { years: new Set(), ps: [] };
    e.years.add(p.year); e.ps.push(p);
    bins.set(b, e);
  }
  return [...bins.entries()].sort((a, b) => a[0] - b[0]).map(([, e]) => {
    const ys = [...e.years].sort((a, b) => a - b);
    const from = ys[0], to = ys[ys.length - 1];
    const out: Period = { label: from === to ? String(from) : `${from}–${to}`, from, to, n: e.ps.length, single: 0, sameType: 0, crossType: 0, pairs: new Map() };
    for (const p of e.ps) {
      const ids = [...new Set(p.institutions!.filter((id) => byId.has(id)))];
      if (ids.length < 2) { out.single++; continue; }
      const ts = [...new Set(ids.map((id) => COARSE[byId.get(id)!.type] ?? "其他"))].sort((a, b) => COARSE_ORDER.indexOf(a) - COARSE_ORDER.indexOf(b));
      if (ts.length < 2) { out.sameType++; continue; }
      out.crossType++;
      for (let a = 0; a < ts.length; a++) for (let b = a + 1; b < ts.length; b++) {
        const k = `${ts[a]} × ${ts[b]}`;
        out.pairs.set(k, (out.pairs.get(k) ?? 0) + 1);
      }
    }
    return out;
  });
}
