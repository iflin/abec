// 「數字裡的動行」頁的統計：舉辦日期、報告時間、作者與單位數、關鍵字。只在建置時執行。
import fs from "node:fs";
import path from "node:path";
import { presenterOnly, presentations, conferences, type Presentation } from "./data";

const WEEK = ["日", "一", "二", "三", "四", "五", "六"];
const DAY = 86400000;
const utc = (s: string) => Date.parse(`${s}T00:00:00Z`);

/** 農曆正月初一（用 ICU 的中國曆法推算，不需外部資料） */
export function lunarNewYear(year: number): string {
  const fmt = new Intl.DateTimeFormat("zh-TW-u-ca-chinese", { month: "numeric", day: "numeric", timeZone: "UTC" });
  for (let t = Date.UTC(year, 0, 15); t < Date.UTC(year, 2, 1); t += DAY) {
    const parts = fmt.formatToParts(new Date(t));
    if (parts.find((p) => p.type === "month")?.value === "1" && parts.find((p) => p.type === "day")?.value === "1") {
      return new Date(t).toISOString().slice(0, 10);
    }
  }
  throw new Error(`找不到 ${year} 年的農曆新年`);
}

export type DateRow = { year: number; start: string; days: number; weekday: string; toNewYear: number; newYear: string };
/** 各屆舉辦日期：開幕日、天數、星期、距農曆新年幾天（負數＝年前） */
export function dateRows(): DateRow[] {
  return conferences()
    .filter((c) => c.dates.length > 0)
    .map((c) => {
      const start = [...c.dates].sort()[0];
      // 第一屆在 12 月底，比較的是「下一個」農曆新年
      const ny = lunarNewYear(Number(start.slice(0, 4)) + (Number(start.slice(5, 7)) >= 6 ? 1 : 0));
      return {
        year: c.year, start, days: c.dates.length, weekday: WEEK[new Date(utc(start)).getUTCDay()],
        toNewYear: Math.round((utc(start) - utc(ny)) / DAY), newYear: ny,
      };
    });
}

export type DurationRow = { year: number; oral: number | null; keynote: number | null; formats: number[] };
/** 各屆口頭報告與專題演講的時間（分鐘，取眾數） */
export function durationRows(): DurationRow[] {
  const by = new Map<number, Presentation[]>();
  for (const p of presentations()) if ((p as Presentation & { duration_min?: number }).duration_min) by.set(p.year, [...(by.get(p.year) ?? []), p]);
  const mode = (xs: number[]) => {
    if (!xs.length) return null;
    const m = new Map<number, number>();
    for (const x of xs) m.set(x, (m.get(x) ?? 0) + 1);
    return [...m.entries()].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0][0];
  };
  const dur = (p: Presentation) => (p as Presentation & { duration_min?: number }).duration_min!;
  return [...by.entries()].sort((a, b) => a[0] - b[0]).map(([year, ps]) => ({
    year,
    oral: mode(ps.filter((p) => p.type === "oral").map(dur)),
    keynote: mode(ps.filter((p) => p.type === "keynote").map(dur)),
    formats: [...new Set(ps.map(dur))].sort((a, b) => a - b),
  }));
}

export type TeamRow = { year: number; n: number; mean: number; bins: number[]; affMean: number | null; affN: number };
export const TEAM_BINS = ["1 人", "2–3 人", "4–5 人", "6 人以上"];
/** 每篇的作者人數與單位數 */
export function teamRows(): TeamRow[] {
  const by = new Map<number, Presentation[]>();
  // 只記錄報告人的發表（2022）作者數不完整，不列入
  for (const p of presentations()) if (p.authors.length && !presenterOnly(p)) by.set(p.year, [...(by.get(p.year) ?? []), p]);
  return [...by.entries()].sort((a, b) => a[0] - b[0]).map(([year, ps]) => {
    const bins = [0, 0, 0, 0];
    for (const p of ps) { const k = p.authors.length; bins[k <= 1 ? 0 : k <= 3 ? 1 : k <= 5 ? 2 : 3]++; }
    const withAff = ps.filter((p) => (p.affiliations?.length ?? 0) > 0);
    return {
      year, n: ps.length,
      mean: ps.reduce((s, p) => s + p.authors.length, 0) / ps.length,
      bins: bins.map((b) => b / ps.length),
      affMean: withAff.length >= ps.length * 0.6 ? withAff.reduce((s, p) => s + p.affiliations!.length, 0) / withAff.length : null,
      affN: withAff.length,
    };
  });
}

// ---- 關鍵字 ----
const normKw = (k: string) => k.normalize("NFKC").trim().toLowerCase().replace(/\s+/g, " ").replace(/[。.;；]$/, "");
// 太籠統、不具資訊量的關鍵字
const KW_STOP = new Set(["臺灣", "台灣", "taiwan", "行為", "生態", "動物", "研究"]);

export type KeywordStat = { kw: string; n: number; early: number; late: number; years: number[] };
export function keywordStats() {
  const ps = presentations().filter((p) => p.keywords?.length);
  const years = [...new Set(ps.map((p) => p.year))].sort((a, b) => a - b);
  const mid = 2016; // 2009–2012 與 2016 之後兩段比較
  const total = { early: ps.filter((p) => p.year < mid).length, late: ps.filter((p) => p.year >= mid).length };
  const m = new Map<string, { label: Map<string, number>; n: number; early: number; late: number; ys: Map<number, number> }>();
  for (const p of ps) {
    for (const raw of new Set(p.keywords!.map((k) => k.trim()).filter(Boolean))) {
      const k = normKw(raw);
      if (k.length < 2 || KW_STOP.has(k)) continue;
      const e = m.get(k) ?? { label: new Map(), n: 0, early: 0, late: 0, ys: new Map() };
      e.label.set(raw, (e.label.get(raw) ?? 0) + 1);
      e.n++;
      if (p.year < mid) e.early++; else e.late++;
      e.ys.set(p.year, (e.ys.get(p.year) ?? 0) + 1);
      m.set(k, e);
    }
  }
  const stats: KeywordStat[] = [...m.values()].map((e) => ({
    kw: [...e.label.entries()].sort((a, b) => b[1] - a[1])[0][0],
    n: e.n, early: e.early / total.early, late: e.late / total.late,
    years: years.map((y) => e.ys.get(y) ?? 0),
  }));
  const top = [...stats].sort((a, b) => b.n - a.n).slice(0, 40);
  const ranked = stats.filter((s) => s.n >= 8);
  const rising = [...ranked].sort((a, b) => (b.late - b.early) - (a.late - a.early)).slice(0, 10);
  const falling = [...ranked].sort((a, b) => (a.late - a.early) - (b.late - b.early)).slice(0, 10);
  return { years, papers: ps.length, total, top, rising, falling, distinct: stats.length };
}

// ---- 官方議題分組（pipeline/abec/groups.py 產生的 data/groups.json）----
export const GROUP_CATS = [
  "行為生態", "族群與群聚生態", "生理生態與形態功能", "分子生態與族群遺傳", "系統分類與親緣地理", "保育與經營管理",
  "動植物交互作用與植物生態", "全球變遷、生態系與理論生態", "生物多樣性調查與公民科學", "教育、產業與社會", "類群專題",
  "機關／學會專場與成果發表", "專題演講", "未分學科／綜合",
];
export type GroupYear = { year: number; groups: { code: string; name: string; category: string | null; count: number | null }[]; topic_groups: number; categories: Record<string, number> };
export function groupYears(): GroupYear[] {
  const g = JSON.parse(fs.readFileSync(path.resolve(process.cwd(), "../data/groups.json"), "utf-8"));
  return g.years as GroupYear[];
}

// ---- 姓氏 ----
// 全國資料：內政部《全國姓名統計分析》（第 8 版，資料基準 2023-06-30）：前十大姓依序如下，合計占總人口 52.79%。
export const NATIONAL_TOP10 = ["陳", "林", "黃", "張", "李", "王", "吳", "劉", "蔡", "楊"];
export const NATIONAL_TOP10_SHARE = 0.5279;
const COMPOUND = ["張簡", "范姜", "歐陽", "司馬", "諸葛", "上官", "東方", "皇甫", "司徒", "公孫", "夏侯", "端木", "慕容", "鍾離", "呂蕭", "張廖", "簡廖"];
export function surnameStats() {
  const ps = (JSON.parse(fs.readFileSync(path.resolve(process.cwd(), "../data/people.json"), "utf-8")) as { name: string }[])
    .map((p) => p.name.trim())
    .filter((n) => /^[一-鿿]{2,4}$/.test(n));
  const m = new Map<string, number>();
  for (const n of ps) {
    const s = COMPOUND.find((c) => n.startsWith(c) && n.length >= 3) ?? n[0];
    m.set(s, (m.get(s) ?? 0) + 1);
  }
  const ranked = [...m.entries()].sort((a, b) => b[1] - a[1]);
  const total = ps.length;
  const top10Share = NATIONAL_TOP10.reduce((s, x) => s + (m.get(x) ?? 0), 0) / total;
  const single = ranked.filter(([, n]) => n === 1).map(([s]) => s);
  return { total, distinct: m.size, top: ranked.slice(0, 20).map(([s, n]) => ({ s, n, share: n / total, nat: NATIONAL_TOP10.indexOf(s) })), top10Share, single };
}

// ---- 研究環境與層級（data/extra/scale/scale.tsv：關鍵詞規則分類，抽查準確率約 74–77%）----
export const ENV3 = [
  { key: "field", label: "涉及野外", from: ["field", "both"] },
  { key: "lab", label: "純實驗室", from: ["lab"] },
  { key: "model", label: "模型與資料分析", from: ["model"] },
];
export const LEVELS = [
  { key: "molecular", label: "分子" }, { key: "individual", label: "個體" }, { key: "population", label: "族群" },
  { key: "community", label: "群聚" }, { key: "ecosystem", label: "生態系" },
];
export type ScaleYear = { year: number; n: number; abstracts: number; env: number[]; envKnown: number; level: number[]; levelKnown: number };
export function scaleYears(): ScaleYear[] {
  const f = path.resolve(process.cwd(), "../data/extra/scale/scale.tsv");
  if (!fs.existsSync(f)) return [];
  const [head, ...rows] = fs.readFileSync(f, "utf-8").trim().split("\n").map((l) => l.split("\t"));
  const ix = (k: string) => head.indexOf(k);
  const hasAbs = new Set(presentations().filter((p) => p.abstract).map((p) => p.id));
  const by = new Map<number, ScaleYear>();
  for (const r of rows) {
    const y = Number(r[ix("year")]);
    const e = by.get(y) ?? { year: y, n: 0, abstracts: 0, env: [0, 0, 0], envKnown: 0, level: [0, 0, 0, 0, 0], levelKnown: 0 };
    e.n++;
    if (hasAbs.has(r[ix("id")])) e.abstracts++;
    const ei = ENV3.findIndex((x) => x.from.includes(r[ix("environment")]));
    if (ei >= 0) { e.env[ei]++; e.envKnown++; }
    const li = LEVELS.findIndex((x) => x.key === r[ix("level")]);
    if (li >= 0) { e.level[li]++; e.levelKnown++; }
    by.set(y, e);
  }
  return [...by.values()].sort((a, b) => a.year - b.year);
}
