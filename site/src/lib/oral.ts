// 口述歷史的清單與 Markdown 解析（src/data/oral-*.md：# 標題、導言、> 編輯說明、## 小節、段落、編號清單）。
import lin from "../data/oral-lin.md?raw";
import li from "../data/oral-li.md?raw";
import linAudio from "../data/oral-lin-audio.json";
import liAudio from "../data/oral-li-audio.json";

/** 原音音軌（pipeline/tools/build_oral_audio.py）：只含文字稿收錄的時段，依段落順序接成一條。 */
export type OralAudio = {
  file: string; duration: number; bytes: number;
  /** p＝正文中第幾個有時間標記的段落；label＝文字稿上的標記；f、src＝原始檔與其中的秒數；at／end＝在新音軌上的秒數 */
  clips: { p: number; label: string; f: number; src: [number, number]; at: number; end: number }[];
  /** 「引句」各句在新音軌上的播放位置（沒有收錄的為 null） */
  quotes: (number | null)[];
};

export type Oral = {
  slug: string; name: string; affil: string; date: string; media: string; raw: string;
  /** 頁首旁的年代影像：這些年份的手冊封面（public/covers/） */
  covers?: number[];
  /** 放大引句：取「引句」小節的第幾句（0 起算） */
  pick: number[];
  related?: { href: string; label: string };
  audio?: OralAudio;
};
export const ORALS: Oral[] = [
  { slug: "lin-yaw-sung", name: "林曜松", affil: "國立臺灣大學動物學系", date: "2018-05-01", media: "錄音約 69 分鐘", raw: lin,
    pick: [3, 8, 5], covers: [1986, 1993, 1995], related: { href: "conferences/1986/", label: "1986 年野生動物保育研討會，林教授是當年的籌備者之一" },
    audio: linAudio as OralAudio },
  { slug: "li-ling-ling", name: "李玲玲", affil: "國立臺灣大學生態學與演化生物學研究所", date: "2018-08", media: "影片片段約 13 分鐘", raw: li,
    pick: [0, 2, 4], covers: [1998, 2008, 2018], related: { href: "history/lin-yaw-sung/", label: "林曜松教授口述歷史（李教授的老師）" },
    audio: liAudio as OralAudio },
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

// ---- 原音：文字稿的時間標記 → 音軌上的位置 ----
const R2 = process.env.DEPLOY === "1" && process.env.PAGES_ORIGIN ? process.env.PAGES_ORIGIN.replace(/\/$/, "") : "";
/** 音檔網址：正式部署時在 R2（與原稿頁面圖同一個網域），本機預覽時在網站裡（scripts/audio.mjs） */
export const audioUrl = (a: OralAudio, withBase: (p: string) => string) => (R2 ? `${R2}/${a.file}` : withBase(a.file));

/** 有時間標記（〔mm:ss–mm:ss〕或〔片段 n〕）的段落；音軌的 p 是正文中這類段落的序號 */
export const TAGGED = /〔(?:\d{1,2}:\d{2}(?:–\d{1,2}:\d{2})?|片段 \d+)〕/;
/** 第 k 個有標記的段落在音軌上的範圍（播放時標示目前的段落）；沒有收錄原音回傳 null */
export function paraSpan(a: OralAudio, k: number): [number, number] | null {
  const cs = a.clips.filter((c) => c.p === k);
  return cs.length ? [Math.min(...cs.map((c) => c.at)), Math.max(...cs.map((c) => c.end))] : null;
}
/**
 * inline() 產生的時間標記改成播放按鈕（只限音軌裡有的）。
 * 正文段落：給段落序號 k，按鈕跳到該段（段內有兩個時段時各自跳到自己的位置）；引句：直接給播放位置 t。
 */
export function playable(html: string, a: OralAudio | undefined, at: { k?: number; t?: number | null }): string {
  if (!a) return html;
  return html.replace(/<span class="tc">((?:\d{1,2}:\d{2}(?:–\d{1,2}:\d{2})?)|片段 \d+)<\/span>/g, (m, label: string) => {
    const mine = at.k == null ? [] : a.clips.filter((c) => c.p === at.k);
    const t = at.k == null ? at.t : (mine.find((c) => c.label === label) ?? mine[0])?.at;
    return t == null ? m : `<button type="button" class="tc play" data-t="${t}" aria-label="播放這一段的原音（${label}）">${label}</button>`;
  });
}
