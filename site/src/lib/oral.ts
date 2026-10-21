// 口述歷史的清單與 Markdown 解析（src/data/oral-*.md：# 標題、導言、> 編輯說明、## 小節、段落、編號清單）。
import lin from "../data/oral-lin.md?raw";
import li from "../data/oral-li.md?raw";

export type Oral = {
  slug: string; name: string; affil: string; date: string; media: string; raw: string;
  /** 頁首旁的年代影像：這些年份的手冊封面（public/covers/） */
  covers?: number[];
  /** 放大引句：取「引句」小節的第幾句（0 起算） */
  pick: number[];
  related?: { href: string; label: string };
};
export const ORALS: Oral[] = [
  { slug: "lin-yaw-sung", name: "林曜松", affil: "國立臺灣大學動物學系", date: "2018-05-01", media: "錄音約 69 分鐘", raw: lin,
    pick: [3, 8, 5], covers: [1986, 1993, 1995], related: { href: "conferences/1986/", label: "1986 年野生動物保育研討會，林教授是當年的籌備者之一" } },
  { slug: "li-ling-ling", name: "李玲玲", affil: "國立臺灣大學生態學與演化生物學研究所", date: "2018-08", media: "影片片段約 13 分鐘", raw: li,
    pick: [0, 2, 4], covers: [1998, 2008, 2018], related: { href: "history/lin-yaw-sung/", label: "林曜松教授口述歷史（李教授的老師）" } },
];

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
/** 行內標記：時間碼、片段序號、待確認、聽不清 */
export const inline = (s: string) => esc(s)
  .replace(/〔(\d{1,2}:\d{2}(?:–\d{1,2}:\d{2})?)〕/g, '<span class="tc">$1</span>')
  .replace(/〔(片段 \d+)〕/g, '<span class="tc">$1</span>')
  .replace(/〔\?〕/g, '<abbr class="q" title="人名或地名待確認">?</abbr>')
  .replace(/〔聽不清〕/g, '<span class="unclear">〔聽不清〕</span>');
export const stripMarks = (s: string) => s.replace(/〔(?:[\d:–]+|片段 \d+)〕/g, "").trim();

export function parseOral(raw: string) {
  const blocks = raw.trim().split(/\n{2,}/);
  const title = blocks.shift()!.replace(/^#\s*/, "");
  const intro = blocks.shift()!;
  const note = blocks[0].startsWith(">") ? blocks.shift()!.replace(/^>\s*/gm, "") : "";
  type Sec = { h: string; items: string[] };
  const secs: Sec[] = [];
  for (const b of blocks) {
    if (b.startsWith("## ")) { secs.push({ h: b.slice(3).trim(), items: [] }); continue; }
    const cur = secs[secs.length - 1];
    if (/^\d+\.\s/.test(b)) cur.items.push(...b.split("\n").map((l) => l.replace(/^\d+\.\s*/, "")));
    else cur.items.push(b.replace(/\n/g, ""));
  }
  const quotes = secs.find((s) => s.h === "引句");
  return { title, intro, note, body: secs.filter((s) => s !== quotes), quotes };
}
