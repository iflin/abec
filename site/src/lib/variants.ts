// 搜尋用的異體字正規化：索引（lib/data.ts 的 cjkGrams）與查詢（lib/pagefind.ts 的 toQuery）兩端都先轉成同一個字，
// 「台灣獼猴」和「臺灣獼猴」才會找到同樣的結果。只收題目、人名、物種名常見的成對寫法。
const PAIRS = "台臺 裏裡 羣群 峯峰 綫線 啓啟 爲為 衆眾 溼濕 踪蹤 栖棲 污汙 烟煙 雕鵰 麽麼 牀床 粧妝 鷄雞 鴈雁 菓果 灶竈";
const MAP = new Map<string, string>();
for (const p of PAIRS.split(" ")) { const [a, b] = [...p]; if (a !== b) MAP.set(a, b); }
export const fold = (s: string) => (/[^\x00-\x7f]/.test(s) ? [...s].map((c) => MAP.get(c) ?? c).join("") : s);
