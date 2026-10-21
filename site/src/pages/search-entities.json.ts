// 搜尋頁的實體捷徑：研究者、物種、研究單位的名稱與網址（只列有個別頁面的）。
import type { APIRoute } from "astro";
import { people, PAGE_MIN } from "../lib/people";
import { species, SPECIES_PAGE_MIN } from "../lib/species";
import { institutions, INST_PAGE_MIN } from "../lib/institutions";

export const GET: APIRoute = () => {
  const out = {
    // [名稱（含其他寫法，以｜分隔）, 網址片段, 篇數]
    people: people().filter((p) => p.count >= PAGE_MIN).map((p) => [[p.name, ...p.aliases, p.name_en ?? ""].filter(Boolean).join("｜"), `people/${p.id}/`, p.count]),
    species: species().filter((s) => s.ids.length >= SPECIES_PAGE_MIN).map((s) => [`${s.name}｜${s.sci}`, `species/${s.id}/`, s.ids.length]),
    institutions: institutions().filter((x) => x.count >= INST_PAGE_MIN).map((x) => [x.name, `institutions/${x.id}/`, x.count]),
  };
  return new Response(JSON.stringify(out), { headers: { "Content-Type": "application/json" } });
};
