// 互動合作關係圖（瀏覽器端）：Canvas 繪製、拖曳平移、滾輪／雙指縮放、搜尋、篩選、點選看合作圈。
// 資料由 pages/people/network.json.ts 在建置時產生，座標已算好。
import { TAXON_DARK, TAXON_LIGHT } from "./taxa";

type Data = {
  years: number[];
  taxa: string[];
  r: number;
  nodes: [string, string, number, number, number, number, number, number][];
  edges: [number, number, number, number, number][];
};
type Node = { id: string; name: string; count: number; first: number; last: number; taxon: number; x: number; y: number; nb: number[] };

// 分類群顏色：全站固定的資料色（lib/taxa.ts）

export function initExplorer(root: HTMLElement) {
  const canvas = root.querySelector("canvas")!;
  const ctx = canvas.getContext("2d")!;
  const $ = <T extends HTMLElement>(sel: string) => root.querySelector(sel) as T;
  const search = $<HTMLInputElement>("#nx-search");
  const list = $<HTMLDataListElement>("#nx-names");
  const minN = $<HTMLSelectElement>("#nx-min");
  const minW = $<HTMLSelectElement>("#nx-w");
  const yFrom = $<HTMLSelectElement>("#nx-from");
  const yTo = $<HTMLSelectElement>("#nx-to");
  const colorBy = $<HTMLSelectElement>("#nx-color");
  const panel = $<HTMLElement>("#nx-panel");
  const tip = $<HTMLElement>("#nx-tip");
  const status = $<HTMLElement>("#nx-status");
  const base = root.dataset.base!;

  let data: Data, nodes: Node[] = [];
  let scale = 1, ox = 0, oy = 0, baseScale = 1; // 世界座標 → 螢幕：sx = x * scale + ox
  let W = 0, H = 0, dpr = 1;
  let hover = -1, selected = -1;
  let dirty = true;
  let colors = { bg: "", text: "", text2: "", line: "", accent: "", label: "", dark: false };

  const readColors = () => {
    const cs = getComputedStyle(root);
    const v = (k: string) => cs.getPropertyValue(k).trim();
    const bg = v("--surface");
    colors = { bg, text: v("--text"), text2: v("--text-2"), line: v("--line"), accent: v("--accent"), label: v("--label"),
      dark: luminance(bg) < 0.4 };
    dirty = true;
  };
  const luminance = (hex: string) => {
    const m = hex.match(/^#?([0-9a-f]{6})$/i);
    if (!m) return 1;
    const n = parseInt(m[1], 16);
    return (0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
  };

  // ---- 篩選 ----
  // 篩選值只在選單改變時讀一次（readFilters），符合條件的連線也先算好；繪製時不再逐條讀選單
  let fMinN = 0, fMinW = 0, fFrom = 0, fTo = 0;
  let visEdges: Data["edges"] = [];
  const visible = (n: Node) => n.count >= fMinN && n.last >= fFrom && n.first <= fTo;
  const edgeOn = (e: Data["edges"][number]) =>
    e[2] >= fMinW && e[4] >= fFrom && e[3] <= fTo && visible(nodes[e[0]]) && visible(nodes[e[1]]);
  const readFilters = () => {
    fMinN = +minN.value; fMinW = +minW.value; fFrom = +yFrom.value; fTo = +yTo.value;
    visEdges = data.edges.filter(edgeOn);
    dirty = true;
  };
  // 圓的大小：原本的像素大小（隨縮放略放大），但不超過佈局時的半徑（data.r），圓就不會互相重疊
  const radius = (n: Node) => Math.min((1.6 + Math.sqrt(n.count) * 0.9) * zoomR(),
    Math.max(1.2, data.r * Math.sqrt(n.count / 2) * scale));
  const zoomR = () => Math.max(0.7, Math.min(2.2, scale / baseScale) ** 0.5);
  const nodeColor = (n: Node, i: number) => {
    if (colorBy.value === "era") {
      // 依開始發表的年代：早期偏赭紅、近期偏綠
      const t = n.first / (data.years.length - 1);
      return t < 0.5 ? mix(colors.label, colors.text2, t * 2) : mix(colors.text2, colors.accent, (t - 0.5) * 2);
    }
    void i;
    const pal = colors.dark ? TAXON_DARK : TAXON_LIGHT;
    return n.taxon >= 0 ? pal[n.taxon] : colors.text2;
  };
  const mix = (a: string, b: string, t: number) => {
    const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
    const c = [16, 8, 0].map((s) => Math.round(((pa >> s) & 255) * (1 - t) + ((pb >> s) & 255) * t));
    return `rgb(${c.join(",")})`;
  };

  // ---- 繪製 ----
  const resize = () => {
    const r = canvas.getBoundingClientRect();
    dpr = Math.min(2, window.devicePixelRatio || 1);
    W = r.width; H = r.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    dirty = true;
  };
  /** 依可見節點的分布（去掉頭尾 2% 的離群點）縮放到填滿畫面 */
  const fit = () => {
    const vis = nodes.filter(visible);
    if (!vis.length) return;
    const q = (arr: number[], t: number) => arr[Math.min(arr.length - 1, Math.max(0, Math.floor(arr.length * t)))];
    const xs = vis.map((n) => n.x).sort((a, b) => a - b), ys = vis.map((n) => n.y).sort((a, b) => a - b);
    const x0 = q(xs, 0.02), x1 = q(xs, 0.98), y0 = q(ys, 0.02), y1 = q(ys, 0.98);
    scale = Math.min((W - 60) / Math.max(0.05, x1 - x0), (H - 60) / Math.max(0.05, y1 - y0));
    ox = W / 2 - ((x0 + x1) / 2) * scale; oy = H / 2 - ((y0 + y1) / 2) * scale;
    dirty = true;
  };
  const sx = (n: Node) => n.x * scale + ox;
  const sy = (n: Node) => n.y * scale + oy;

  const draw = () => {
    if (!dirty) return;
    dirty = false;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = colors.bg;
    ctx.fillRect(0, 0, W, H);
    const focus = selected >= 0 ? selected : hover;
    const nbSet = focus >= 0 ? new Set([focus, ...nodes[focus].nb]) : null;

    // 連線：樣式只由「是否連到焦點」與合作篇數決定，同樣式的線合併成一筆路徑繪製（上萬條線逐條 stroke 很慢）
    ctx.lineCap = "round";
    const groups = new Map<number, Data["edges"]>(); // key：合作篇數，連到焦點的再加 10000
    for (const e of visEdges) {
      const k = e[2] + (nbSet && (e[0] === focus || e[1] === focus) ? 10000 : 0);
      const g = groups.get(k);
      if (g) g.push(e); else groups.set(k, [e]);
    }
    for (const k of [...groups.keys()].sort((a, b) => a - b)) { // 連到焦點的最後畫，疊在上面
      const hot = k >= 10000, w = k % 10000;
      ctx.globalAlpha = hot ? 0.85 : nbSet ? 0.05 : Math.min(0.55, 0.12 + w * 0.06);
      ctx.strokeStyle = hot ? colors.label : colors.text2;
      ctx.lineWidth = Math.min(5, 0.5 + Math.log2(1 + w) * (hot ? 1.1 : 0.6));
      ctx.beginPath();
      for (const e of groups.get(k)!) {
        const a = nodes[e[0]], b = nodes[e[1]];
        ctx.moveTo(sx(a), sy(a)); ctx.lineTo(sx(b), sy(b));
      }
      ctx.stroke();
    }
    // 節點
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      if (!visible(n)) continue;
      const x = sx(n), y = sy(n);
      if (x < -20 || y < -20 || x > W + 20 || y > H + 20) continue;
      ctx.globalAlpha = nbSet && !nbSet.has(i) ? 0.15 : 1;
      ctx.fillStyle = nodeColor(n, i);
      ctx.beginPath(); ctx.arc(x, y, radius(n), 0, Math.PI * 2); ctx.fill();
      if (i === focus) { ctx.strokeStyle = colors.text; ctx.lineWidth = 2; ctx.stroke(); }
    }
    ctx.globalAlpha = 1;
    // 標籤：焦點與其合作者優先，其餘依篇數；以格子佔位避免重疊
    const occupied = new Set<string>();
    const put = (n: Node, bold: boolean) => {
      const x = sx(n), y = sy(n) - radius(n) - 4;
      if (x < 0 || x > W || y < 10 || y > H) return;
      ctx.font = `${bold ? 600 : 400} ${bold ? 13 : 11.5}px "PingFang TC", "Microsoft JhengHei", "Noto Sans TC", system-ui, sans-serif`;
      const w = ctx.measureText(n.name).width;
      const cells: string[] = [];
      for (let gx = Math.floor((x - w / 2) / 14); gx <= Math.floor((x + w / 2) / 14); gx++) cells.push(`${gx},${Math.floor(y / 14)}`, `${gx},${Math.floor((y - 10) / 14)}`);
      if (!bold && cells.some((c) => occupied.has(c))) return;
      cells.forEach((c) => occupied.add(c));
      ctx.lineWidth = 3; ctx.strokeStyle = colors.bg; ctx.fillStyle = colors.text; ctx.textAlign = "center";
      ctx.strokeText(n.name, x, y); ctx.fillText(n.name, x, y);
    };
    if (nbSet) { put(nodes[focus], true); for (const j of nodes[focus].nb) if (visible(nodes[j])) put(nodes[j], false); }
    const z = scale / baseScale;
    const minCount = z > 4 ? 2 : z > 2 ? 5 : z > 1.3 ? 9 : 14;
    for (const i of order) { const n = nodes[i]; if (n.count < minCount) break; if (visible(n) && (!nbSet || !nbSet.has(i))) put(n, false); }
  };
  let order: number[] = [];
  const loop = () => { draw(); requestAnimationFrame(loop); };

  // ---- 互動 ----
  const pick = (mx: number, my: number) => {
    let best = -1, bd = 1e9;
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      if (!visible(n)) continue;
      const d = Math.hypot(sx(n) - mx, sy(n) - my);
      if (d < Math.max(6, radius(n) + 3) && d < bd) { bd = d; best = i; }
    }
    return best;
  };
  const showTip = (i: number, mx: number, my: number) => {
    if (i < 0) { tip.hidden = true; return; }
    const n = nodes[i];
    tip.textContent = `${n.name}・${n.count} 篇・${data.years[n.first]}–${data.years[n.last]}`;
    tip.style.left = `${Math.min(W - 160, mx + 12)}px`; tip.style.top = `${my + 12}px`;
    tip.hidden = false;
  };
  const select = (i: number, zoomTo = false) => {
    selected = i;
    dirty = true;
    if (i < 0) { panel.hidden = true; history.replaceState(null, "", location.pathname + location.search); return; }
    const n = nodes[i];
    if (zoomTo) { scale = Math.max(scale, baseScale * 3); ox = W / 2 - n.x * scale; oy = H / 2 - n.y * scale; }
    const nbs = data.edges.filter((e) => e[0] === i || e[1] === i).map((e) => ({ j: e[0] === i ? e[1] : e[0], w: e[2], f: e[3], l: e[4] }))
      .sort((a, b) => b.w - a.w);
    panel.innerHTML = "";
    const h = document.createElement("h2"); h.textContent = n.name; panel.append(h);
    const meta = document.createElement("p"); meta.className = "muted";
    meta.textContent = `${n.count} 篇・${data.years[n.first]}–${data.years[n.last]}・${nbs.length} 位合作者`;
    panel.append(meta);
    const a = document.createElement("a"); a.href = `${base}people/${n.id}/`; a.textContent = "看研究者頁面 →"; a.className = "go"; panel.append(a);
    if (nbs.length) {
      const sub = document.createElement("h3"); sub.textContent = "合作最多"; panel.append(sub);
      const ul = document.createElement("ul");
      for (const nb of nbs.slice(0, 15)) {
        const li = document.createElement("li");
        const b = document.createElement("button"); b.type = "button"; b.textContent = nodes[nb.j].name;
        b.addEventListener("click", () => select(nb.j, true));
        const s = document.createElement("span"); s.className = "mono"; s.textContent = `${nb.w} 篇`;
        s.title = `${data.years[nb.f]}–${data.years[nb.l]}`;
        li.append(b, s); ul.append(li);
      }
      panel.append(ul);
    }
    const close = document.createElement("button"); close.type = "button"; close.className = "close"; close.setAttribute("aria-label", "關閉"); close.textContent = "×";
    close.addEventListener("click", () => select(-1)); panel.prepend(close);
    panel.hidden = false;
    history.replaceState(null, "", `#${n.id}`);
    status.textContent = `已選取 ${n.name}，${nbs.length} 位合作者`;
  };

  let drag: { x: number; y: number; ox: number; oy: number; moved: boolean; pan: boolean } | null = null;
  let touch = false;
  const wheelHint = $<HTMLElement>("#nx-wheel");
  // Esc 關閉側欄
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) { select(-1); canvas.focus(); } });
  const pointers = new Map<number, { x: number; y: number }>();
  let pinch: { d: number; scale: number; cx: number; cy: number; ox: number; oy: number } | null = null;
  const local = (e: PointerEvent | WheelEvent) => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    const [x, y] = local(e);
    pointers.set(e.pointerId, { x, y });
    // 觸控：單指交給瀏覽器捲動頁面（只用來點選），雙指才縮放、移動關係圖
    touch = e.pointerType === "touch";
    if (pointers.size === 2) {
      const [p, q] = [...pointers.values()];
      pinch = { d: Math.hypot(p.x - q.x, p.y - q.y), scale, cx: (p.x + q.x) / 2, cy: (p.y + q.y) / 2, ox, oy };
      drag = null;
    } else drag = { x, y, ox, oy, moved: false, pan: !touch };
  });
  canvas.addEventListener("pointermove", (e) => {
    const [x, y] = local(e);
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, { x, y });
    if (pinch && pointers.size === 2) {
      const [p, q] = [...pointers.values()];
      const k = Math.hypot(p.x - q.x, p.y - q.y) / pinch.d;
      const cx = (p.x + q.x) / 2, cy = (p.y + q.y) / 2;
      scale = pinch.scale * k; ox = cx - (pinch.cx - pinch.ox) * k; oy = cy - (pinch.cy - pinch.oy) * k;
      dirty = true; return;
    }
    if (drag) {
      if (Math.abs(x - drag.x) + Math.abs(y - drag.y) > (drag.pan ? 3 : 10)) drag.moved = true;
      if (!drag.pan) return;
      ox = drag.ox + x - drag.x; oy = drag.oy + y - drag.y; dirty = true; tip.hidden = true; return;
    }
    const i = pick(x, y);
    if (i !== hover) { hover = i; dirty = true; canvas.style.cursor = i >= 0 ? "pointer" : "grab"; }
    showTip(i, x, y);
  });
  const up = (e: PointerEvent) => {
    pointers.delete(e.pointerId);
    if (pinch && pointers.size < 2) { pinch = null; drag = null; return; }
    if (drag && !drag.moved) { const [x, y] = local(e); select(pick(x, y)); }
    drag = null;
  };
  canvas.addEventListener("pointerup", up);
  canvas.addEventListener("pointercancel", up);
  canvas.addEventListener("pointerleave", () => { hover = -1; tip.hidden = true; dirty = true; });
  // 滾輪：一般捲動留給頁面；按住 Ctrl／⌘（觸控板雙指縮放也會帶 ctrlKey）才縮放關係圖
  let hintTimer = 0;
  canvas.addEventListener("wheel", (e) => {
    if (!e.ctrlKey && !e.metaKey) {
      wheelHint.hidden = false;
      clearTimeout(hintTimer); hintTimer = window.setTimeout(() => { wheelHint.hidden = true; }, 1400);
      return;
    }
    e.preventDefault();
    wheelHint.hidden = true;
    const [x, y] = local(e);
    const k = Math.exp(-e.deltaY * 0.0015);
    const ns = Math.max(baseScale / 3, Math.min(baseScale * 40, scale * k));
    ox = x - (x - ox) * (ns / scale); oy = y - (y - oy) * (ns / scale); scale = ns; dirty = true;
  }, { passive: false });
  const zoomBy = (k: number) => { const ns = scale * k; ox = W / 2 - (W / 2 - ox) * k; oy = H / 2 - (H / 2 - oy) * k; scale = ns; dirty = true; };
  $<HTMLButtonElement>("#nx-in").addEventListener("click", () => zoomBy(1.4));
  $<HTMLButtonElement>("#nx-out").addEventListener("click", () => zoomBy(1 / 1.4));
  $<HTMLButtonElement>("#nx-fit").addEventListener("click", () => { fit(); select(-1); });
  for (const el of [minN, minW, yFrom, yTo, colorBy]) el.addEventListener("change", () => { dirty = true; updateCount(); });
  colorBy.addEventListener("change", updateLegend);
  const findByName = () => {
    const q = search.value.trim();
    if (!q) return;
    const i = nodes.findIndex((n) => n.name === q) >= 0 ? nodes.findIndex((n) => n.name === q) : nodes.findIndex((n) => n.name.includes(q));
    if (i < 0) { status.textContent = `找不到「${q}」（只收錄發表 2 篇以上的研究者）`; return; }
    if (!visible(nodes[i])) { minN.value = "2"; yFrom.value = "0"; yTo.value = String(data.years.length - 1); updateCount(); }
    select(i, true);
  };
  search.addEventListener("change", findByName);
  root.querySelector("form")!.addEventListener("submit", (e) => { e.preventDefault(); findByName(); });
  new ResizeObserver(() => { const keep = W; resize(); if (!keep && nodes.length) { fit(); baseScale = scale; } }).observe(canvas);
  new MutationObserver(readColors).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", readColors);

  function updateCount() {
    readFilters();
    const n = nodes.filter(visible).length;
    const e = visEdges.length;
    $<HTMLElement>("#nx-count").textContent = `${n.toLocaleString()} 位研究者・${e.toLocaleString()} 條合作連線`;
  }
  function updateLegend() {
    const lg = $<HTMLElement>("#nx-legend");
    lg.innerHTML = "";
    if (colorBy.value === "era") {
      lg.innerHTML = `<span class="ramp"></span><span>${data.years[0]} 年開始發表</span><span>→</span><span>${data.years[data.years.length - 1]} 年</span>`;
      return;
    }
    const pal = colors.dark ? TAXON_DARK : TAXON_LIGHT;
    for (const [i, key] of data.taxa.entries()) {
      const s = document.createElement("span");
      s.innerHTML = `<i style="background:${pal[i]}"></i>${root.dataset[`t${key}`] ?? key}`;
      lg.append(s);
    }
  }

  fetch(root.dataset.src!).then((r) => r.json()).then((d: Data) => {
    data = d;
    nodes = d.nodes.map(([id, name, count, first, last, taxon, x, y]) => ({ id, name, count, first, last, taxon, x, y, nb: [] }));
    for (const [i, j] of d.edges) { nodes[i].nb.push(j); nodes[j].nb.push(i); }
    order = nodes.map((_, i) => i).sort((a, b) => nodes[b].count - nodes[a].count);
    for (const [i, y] of d.years.entries()) { yFrom.add(new Option(String(y), String(i))); yTo.add(new Option(String(y), String(i))); }
    yFrom.value = "0"; yTo.value = String(d.years.length - 1);
    readFilters(); readColors(); resize(); fit(); baseScale = scale; updateCount(); updateLegend();
    // 姓名建議清單（約 3,000 筆）等關係圖畫好之後再建立，不擋第一次繪製
    const idle = (window as any).requestIdleCallback ?? ((f: () => void) => setTimeout(f, 300));
    idle(() => { for (const n of [...nodes].sort((a, b) => b.count - a.count)) list.append(new Option(n.name)); });
    root.classList.add("ready");
    const hash = decodeURIComponent(location.hash.slice(1));
    const i = nodes.findIndex((n) => n.id === hash);
    if (i >= 0) {
      // 從研究者頁連過來的人可能低於預設篩選門檻：放寬到全部顯示
      if (!visible(nodes[i])) { minN.value = "2"; minW.value = "1"; updateCount(); }
      select(i, true);
      canvas.parentElement!.scrollIntoView({ block: "center" });
    }
    loop();
  }).catch(() => { status.textContent = "資料載入失敗，請重新整理頁面。"; });
}
