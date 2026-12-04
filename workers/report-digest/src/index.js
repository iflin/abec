// 讀者錯誤回報的每日通知信（設定見 ../wrangler.toml）。
// 找出狀態為 new、還沒通知過的回報 → 寄一封純文字摘要信 → 記下 notified 時間。沒有新回報就不寄。
import { EmailMessage } from "cloudflare:email";

const SITE = "https://cabe.tw";
const SECTION = { title: "題目", authors: "作者", affiliation: "單位", abstract: "摘要" };
const MAX_LISTED = 50;

const twTime = (iso) =>
  new Date(iso).toLocaleString("zh-TW", { timeZone: "Asia/Taipei", hour12: false, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });

function body(rows) {
  const out = [`有 ${rows.length} 筆新的錯誤回報。`, ""];
  for (const r of rows.slice(0, MAX_LISTED)) {
    out.push(`#${r.id}  ${r.paper}${r.section ? `（${SECTION[r.section] ?? r.section}）` : ""}  ${twTime(r.created)}`);
    out.push(`${SITE}/p/${r.paper}/`);
    if (r.original || r.correction) out.push(`原文：${r.original ?? "（未填）"}`, `應為：${r.correction ?? "（未填）"}`);
    if (r.note) out.push(`說明：${r.note}`);
    if (r.context) out.push(`前後文：…${r.context}…`);
    out.push("");
  }
  if (rows.length > MAX_LISTED) out.push(`另有 ${rows.length - MAX_LISTED} 筆未列出（數量異常，可能是灌水）。`, "");
  out.push("查看與標記：python3 pipeline/tools/reports.py", "（這封信由 cabe-report-digest Worker 自動寄出）");
  return out.join("\n");
}

// UTF-8 → base64（每 76 字元換行）
function b64(s) {
  const bytes = new TextEncoder().encode(s);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/.{76}/g, "$&\r\n");
}
const encWord = (s) => `=?UTF-8?B?${btoa(String.fromCharCode(...new TextEncoder().encode(s)))}?=`;

function mime({ from, to, subject, text }) {
  const domain = from.split("@")[1];
  return [
    `From: ${encWord("動行資料庫")} <${from}>`,
    `To: <${to}>`,
    `Subject: ${encWord(subject)}`,
    `Date: ${new Date().toUTCString()}`,
    `Message-ID: <${crypto.randomUUID()}@${domain}>`,
    "MIME-Version: 1.0",
    "Content-Type: text/plain; charset=UTF-8",
    "Content-Transfer-Encoding: base64",
    "",
    b64(text),
  ].join("\r\n");
}

export async function digest(env) {
  const { results: rows } = await env.DB.prepare(
    "SELECT * FROM reports WHERE status = 'new' AND notified IS NULL ORDER BY id",
  ).all();
  if (!rows.length) return { sent: 0 };
  if (!env.NOTIFY_TO) throw new Error("NOTIFY_TO 未設定（npx wrangler secret put NOTIFY_TO）");
  const raw = mime({ from: env.FROM, to: env.NOTIFY_TO, subject: `動行資料庫：${rows.length} 筆新的錯誤回報`, text: body(rows) });
  await env.MAIL.send(new EmailMessage(env.FROM, env.NOTIFY_TO, raw));
  const ids = rows.map((r) => r.id);
  await env.DB.prepare(`UPDATE reports SET notified = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id IN (${ids.map(() => "?").join(",")})`)
    .bind(...ids).run();
  return { sent: ids.length };
}

export default {
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(digest(env).then((r) => console.log(`通知：${r.sent} 筆`)));
  },
};
