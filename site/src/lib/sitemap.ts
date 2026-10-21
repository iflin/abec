// 網站地圖：頁首選單（窄螢幕）與頁尾共用的分組入口。頁首寬螢幕的導覽列另見 layouts/Base.astro 的 nav。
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
      { href: "", label: "四十年的數據故事" },
      { href: "insights/", label: "數字裡的動行" },
      { href: "history/", label: "口述歷史" },
    ],
  },
  {
    title: "關於",
    links: [
      { href: "about/", label: "關於資料" },
      { href: "download/", label: "資料下載" },
    ],
  },
];
