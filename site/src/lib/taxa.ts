// 分類群與研究主題的名稱，以及分類群剪影（單色線稿，24×24，stroke 用 currentColor）。
// 伺服器端（Astro 元件）與瀏覽器端（搜尋結果）共用。

export const TAXA: Record<string, string> = {
  bird: "鳥類",
  mammal: "哺乳類",
  reptile: "爬行類",
  amphibian: "兩棲類",
  fish: "魚類",
  insect: "昆蟲",
  invertebrate: "其他無脊椎動物",
  plant: "植物",
  other: "真菌與微生物",
};
export const TAXA_ORDER = Object.keys(TAXA);
/** 全站固定的分類群資料色（依 TAXA_ORDER）：暗色是首頁粒子故事的配色，亮色為同色系加深以維持對比 */
// 2026-12 依色覺模擬（Machado 2009，嚴重程度 1.0）調整：九色兩兩在一般、紅色盲、綠色盲下 ΔE 都 ≥ 12.5
// （亮色版藍色盲 ≥ 9.9）。第 9 色「真菌與微生物」原本在綠色盲下與兩棲類幾乎同色（暗色 ΔE 6.9、亮色 2.3），
// 改為暗色較亮的銀灰、亮色較深的炭灰。暗色版對 #0d1b24（海洋深潛）對比 ≥ 4.9，亮色版對 #eef2ec（晨霧苔原）≥ 3（圖形元素門檻）；
// 亮色鳥類 #B58300 在晨霧苔原底上只有 2.99，改為 #B87F05（3.05，色覺模擬 ΔE 仍 ≥ 12.1）
export const TAXON_DARK = ["#E5B431", "#E8743B", "#A6D55B", "#5FD3B5", "#67A9E9", "#DA71A4", "#A48CFE", "#4FB06D", "#E0E4E6"];
export const TAXON_LIGHT = ["#B87F05", "#C15321", "#638E37", "#269179", "#346DAF", "#B74B90", "#7258C9", "#2D7D48", "#545C51"];
/** 分類群色的 CSS 變數：[data-taxon] 元素可用 var(--taxon) 取得該類的顏色（依主題切換） */
export const taxonCss = () => TAXA_ORDER.map((k, i) =>
  `[data-taxon="${k}"]{--taxon:${TAXON_DARK[i]}}:root[data-theme="light"] [data-taxon="${k}"]{--taxon:${TAXON_LIGHT[i]}}`).join("");

export const TOPICS: Record<string, string> = {
  behavior: "動物行為",
  population: "族群生態與生活史",
  community: "群聚、生態系與多樣性",
  physiology: "生理與形態",
  molecular: "分子生態與族群遺傳",
  systematics: "分類、親緣與演化",
  interaction: "物種交互作用",
  conservation: "保育與經營管理",
  global: "全球變遷與巨觀生態",
  data: "公民科學與生態資訊",
  education: "環境教育與人文",
  industry: "生態產業與旅遊",
  plant: "植物生態",
};

export const TOPIC_ORDER = Object.keys(TOPICS);

// 手繪感的簡潔線稿；只用 path／circle／ellipse，方便內嵌
const ICONS: Record<string, string> = {
  bird: `<path d="M3.6 15.4c2.6 2.6 7.4 3 10.4 1.4 2.4-1.2 3.8-3.6 3.8-6.2V8.4l2.6-.9-2.6-1.2A3.3 3.3 0 0 0 12.4 7c0 .6.2 1.2.5 1.7-3 .9-6.4 3-9.3 6.7Z"/><path d="M9.4 17.4 8.4 20.4M12.8 17.4l.7 3M3.6 15.4l-2 .9"/><circle cx="15.5" cy="7.5" r=".55" fill="currentColor"/>`,
  mammal: `<path d="M4.2 16.2c0-4.1 3.4-7.2 8-7.2 3.1 0 5.5 1.3 6.7 3.5l2.3 1-1.9 1.6c-.6 1.9-2.6 3.1-5 3.1H6.1"/><path d="M6.1 18.2c-1.8-.2-2.9 1.3-2.2 3"/><circle cx="15.8" cy="9.4" r="1.7"/><circle cx="18.3" cy="12.4" r=".45" fill="currentColor"/><path d="M8.6 18.2v1.8M13 18.2v1.8"/>`,
  reptile: `<path d="M2.8 8.6c1.6-1.5 3.7-1.6 5.1 0 1.2 1.4 2.4 4.7 4.7 5.7 2.6 1.2 5.3.2 6.7 1.6 1 1 .6 2.7-.6 3.4"/><path d="M8.4 9.8 6.5 12.4M9.7 11.4l2-1.9M12.6 14.4l-1 2.7M14.9 15.1l1.2-2.6"/><circle cx="4.5" cy="8.2" r=".45" fill="currentColor"/>`,
  amphibian: `<path d="M12 6.2c-2.2 0-3.6 1.2-4 2.6-1.8.6-3 2.2-3 4.4 0 3 3 5 7 5s7-2 7-5c0-2.2-1.2-3.8-3-4.4-.4-1.4-1.8-2.6-4-2.6Z"/><circle cx="9.3" cy="8.4" r="1.1"/><circle cx="14.7" cy="8.4" r="1.1"/><path d="M6 15.6 3 18.2l2.1.5M18 15.6l3 2.6-2.1.5M7.5 11.2 4 9.6M16.5 11.2 20 9.6"/>`,
  fish: `<path d="M21 12c-2.6-3.6-6.2-5-9.6-5C7.8 7 5.4 9.2 4 12c1.4 2.8 3.8 5 7.4 5 3.4 0 7-1.4 9.6-5Z"/><path d="M4 12 2 8.8v6.4L4 12M15 9.2c-1 1.6-1 4 0 5.6"/><circle cx="17.4" cy="11" r=".6" fill="currentColor"/>`,
  insect: `<ellipse cx="12" cy="14.2" rx="4.8" ry="5.9"/><path d="M12 8.3v11.8M9.6 6.4a2.4 2.4 0 0 1 4.8 0M10.1 5.1 8.5 2.8M13.9 5.1l1.6-2.3M7.3 12 4.1 10.4M7.2 15H4M7.6 18l-3 1.8M16.7 12l3.2-1.6M16.8 15H20M16.4 18l3 1.8"/>`,
  invertebrate: `<path d="M7 13.2c0-2.8 2.2-4.4 5-4.4s5 1.6 5 4.4-2.2 4-5 4-5-1.2-5-4Z"/><path d="M8.7 9.7 6.3 6.5M15.3 9.7l2.4-3.2M4.8 4.2c-1.3 1.4-.8 3.5 1.4 3.3.4-1.3 0-2.5-1.4-3.3ZM19.2 4.2c1.3 1.4.8 3.5-1.4 3.3-.4-1.3 0-2.5 1.4-3.3ZM7.2 13.8l-3.6-.8M7.4 15.6 4 16.8M8.7 16.7l-2.4 3M16.8 13.8l3.6-.8M16.6 15.6l3.4 1.2M15.3 16.7l2.4 3"/><circle cx="10.6" cy="10.6" r=".45" fill="currentColor"/><circle cx="13.4" cy="10.6" r=".45" fill="currentColor"/>`,
  plant: `<path d="M12 21.2V9.2M12 13.4c-3.7 0-6.1-2.4-6.5-6.1 3.7 0 6.3 2.4 6.5 6.1ZM12 10.2c.4-3.5 2.8-5.7 6.5-5.7-.2 3.5-2.8 5.7-6.5 5.7ZM12 17.4c2.4-.2 4-1.5 4.4-3.8-2.3.1-4 1.4-4.4 3.8Z"/>`,
  other: `<ellipse cx="12" cy="12" rx="6.2" ry="4.2" transform="rotate(-30 12 12)"/><circle cx="10.4" cy="12.7" r="1"/><circle cx="13.7" cy="10.8" r=".7"/><path d="M17.2 7.3 19.6 4.9M6.8 16.7 4.4 19.1M18.7 10.1l2.3.4M5.3 13.9 3 13.5"/>`,
  none: `<path d="M5 4.5h9.5L19 9v10.5H5Z"/><path d="M14.5 4.5V9H19M8 13h8M8 16h5"/>`,
};

export function taxonSvg(key: string | null | undefined, size = 22, title?: string): string {
  const k = key && ICONS[key] ? key : "none";
  const label = title ?? (key ? TAXA[key] : "未標註分類群");
  return `<svg class="taxon-icon"${key && ICONS[key] ? ` data-taxon="${key}"` : ""} viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="${label}"><title>${label}</title>${ICONS[k]}</svg>`;
}
