// 讀者錯誤回報：POST /api/report（JSON）→ 存進 D1（綁定 DB，見 wrangler.toml）。
// 不存 IP、User-Agent 或聯絡方式。防灌水：同源檢查、隱藏欄位、開表單到送出至少 3 秒、長度上限、全站每 10 分鐘上限。

const LIMITS = { original: 500, correction: 500, note: 1000, context: 400 };
const MAX_PER_10_MIN = 30;

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });

const clip = (v, n) => (typeof v === "string" ? v.replace(/\r\n?/g, "\n").trim().slice(0, n) : "");

export async function onRequestPost({ request, env }) {
  const origin = request.headers.get("origin");
  if (!origin || new URL(origin).host !== new URL(request.url).host) return json({ ok: false, error: "origin" }, 403);

  let d;
  try {
    d = await request.json();
  } catch {
    return json({ ok: false, error: "format" }, 400);
  }
  // 隱藏欄位有值或填得太快：當作成功回應，但不存
  if (d.website || !(Number(d.elapsed) >= 3000)) return json({ ok: true });

  const paper = typeof d.paper === "string" && /^[0-9A-Za-z-]{4,40}$/.test(d.paper) ? d.paper : null;
  const section = typeof d.section === "string" && /^[a-z-]{1,20}$/.test(d.section) ? d.section : null;
  const r = Object.fromEntries(Object.entries(LIMITS).map(([k, n]) => [k, clip(d[k], n)]));
  if (!paper) return json({ ok: false, error: "paper" }, 400);
  if (!r.correction && !r.note) return json({ ok: false, error: "empty" }, 400);

  const recent = await env.DB.prepare("SELECT count(*) AS n FROM reports WHERE created > strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-10 minutes')").first();
  if (recent.n >= MAX_PER_10_MIN) return json({ ok: false, error: "busy" }, 429);

  await env.DB.prepare("INSERT INTO reports (paper, section, original, correction, note, context) VALUES (?, ?, ?, ?, ?, ?)")
    .bind(paper, section, r.original || null, r.correction || null, r.note || null, r.context || null)
    .run();
  return json({ ok: true });
}

export const onRequest = () => json({ ok: false, error: "method" }, 405);
