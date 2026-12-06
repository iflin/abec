// 研究物種（對照臺灣物種名錄 TaiCOL；pipeline/tools/build_species.py 產生 src/data/species.json）。只在建置時執行。
import data from "../data/species.json";

export type Species = {
  id: string; name: string; sci: string; cls: string; order: string; family: string;
  endemic: "species" | "subspecies" | null; protected: "I" | "II" | "III" | null;
  taicol?: string | null; sub_sci?: string | null; alien: string | null; redlist: string | null; iucn: string | null; ids: string[];
};
export const species = () => data as Species[];
/** 有個別頁面的門檻 */
export const SPECIES_PAGE_MIN = 2;
export const TAICOL_DATE = "2026-10-21";

export const CLASS_ZH: Record<string, string> = {
  Aves: "鳥類", Mammalia: "哺乳類", Reptilia: "爬行類", Amphibia: "兩棲類", Actinopteri: "魚類", Chondrichthyes: "魚類", Elasmobranchii: "魚類", Holocephali: "魚類",
  Insecta: "昆蟲", Arachnida: "蛛形類", Malacostraca: "甲殼類", Copepoda: "甲殼類", Thecostraca: "甲殼類", Branchiopoda: "甲殼類",
  Gastropoda: "軟體動物", Bivalvia: "軟體動物", Cephalopoda: "軟體動物",
  Hexacorallia: "珊瑚與刺胞動物", Octocorallia: "珊瑚與刺胞動物",
  Magnoliopsida: "植物", Pinopsida: "植物", Polypodiopsida: "植物", Lycopodiopsida: "植物", Cycadopsida: "植物", Florideophyceae: "藻類",
};
export const CLASS_ORDER = ["鳥類", "哺乳類", "爬行類", "兩棲類", "魚類", "昆蟲", "蛛形類", "甲殼類", "軟體動物", "珊瑚與刺胞動物", "植物", "藻類", "其他"];
export const classZh = (c: string) => CLASS_ZH[c] ?? "其他";
export const PROTECTED_LABEL: Record<string, string> = { I: "瀕臨絕種（I 級）", II: "珍貴稀有（II 級）", III: "其他應予保育（III 級）" };
export const ALIEN_LABEL: Record<string, string> = { invasive: "入侵種", naturalized: "歸化種", cultured: "栽培／圈養", native: "原生" };

let _byPaper: Map<string, Species[]> | null = null;
export function speciesOf(id: string): Species[] {
  if (!_byPaper) {
    _byPaper = new Map();
    for (const s of species()) for (const i of s.ids) _byPaper.set(i, [...(_byPaper.get(i) ?? []), s]);
  }
  return _byPaper.get(id) ?? [];
}

/** 把文字中的二名法學名包成斜體（只認物種名錄裡出現過的屬名，避免把一般英文誤判）。回傳已跳脫的 HTML。 */
let _genera: RegExp | null = null;
export function sciHTML(text: string): string {
  const esc = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  if (!_genera) {
    const gs = [...new Set(species().map((s) => s.sci.split(/\s+/)[0]).filter((g) => /^[A-Z][a-z]{2,}$/.test(g)))];
    _genera = new RegExp(`\\b((?:${gs.join("|")})(?: \\([A-Z][a-z]+\\))? (?:[a-z]{3,}(?: [a-z]{3,})?|spp?\\.))(?![A-Za-z])`, "g");
  }
  return esc.replace(_genera, '<i class="sci">$1</i>');
}

/** 一組發表中最常研究的物種（名錄正式名，與物種頁同口徑）。 */
export function topSpecies(ids: string[], n: number): string[] {
  const c = new Map<string, number>();
  for (const id of ids) for (const sp of speciesOf(id)) c.set(sp.name, (c.get(sp.name) ?? 0) + 1);
  return [...c.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "zh-Hant")).slice(0, n).map(([s]) => s);
}
