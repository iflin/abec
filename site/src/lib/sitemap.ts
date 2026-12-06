// 網站地圖：電腦版親緣樹（components/nav/SiteTree）、手機羅盤（components/nav/SiteCompass）與頁尾共用的分組入口。
export const SITE_GROUPS: { title: string; links: { href: string; label: string; desc?: string }[] }[] = [
  {
    title: "查資料",
    links: [
      { href: "search/", label: "搜尋與瀏覽", desc: "題目、作者、單位、摘要" },
      { href: "conferences/", label: "歷屆研討會", desc: "1986–2026 每一屆" },
      { href: "taxa/", label: "分類群" },
      { href: "species/", label: "研究物種", desc: "對照臺灣物種名錄" },
    ],
  },
  {
    title: "人與地方",
    links: [
      { href: "people/", label: "研究者" },
      { href: "people/network/", label: "合作關係圖" },
      { href: "institutions/", label: "研究單位" },
      { href: "places/", label: "研究地點地圖" },
    ],
  },
  {
    title: "故事與數字",
    links: [
      { href: "", label: "四十年的資料故事" },
      { href: "insights/", label: "數字裡的動行" },
      { href: "history/", label: "口述歷史" },
    ],
  },
  {
    title: "關於",
    links: [
      { href: "about/", label: "關於資料" },
      // 資料下載頁（pages/_download.astro）在資料補齊前暫不開放；重新開放時把這行加回來，並把檔名改回 download.astro
      // { href: "download/", label: "資料下載" },
    ],
  },
];

/** 依網址（不含 base 的相對路徑，例如 "taxa/bird/"）找出所在的分組與入口：取最長相符的 href。
 *  單篇發表頁（p/）歸到「搜尋與瀏覽」。找不到時回傳 null。 */
export function locate(rel: string): { group: number; href: string } | null {
  let best: { group: number; href: string } | null = null;
  SITE_GROUPS.forEach((g, gi) => g.links.forEach((l) => {
    const hit = l.href === "" ? rel === "" : rel.startsWith(l.href);
    if (hit && (!best || l.href.length > best.href.length)) best = { group: gi, href: l.href };
  }));
  if (!best && rel.startsWith("p/")) best = { group: 0, href: "search/" };
  return best;
}
