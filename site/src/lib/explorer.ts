// 互動合作關係圖（瀏覽器端）：Canvas 繪製、拖曳平移、滾輪／雙指縮放、搜尋、篩選、點選看合作圈。
// 拖曳節點可移動它（鄰居以輕量彈簧跟著動，見 node-drag.ts），放下後固定；雙擊固定的節點取消固定。
// 資料由 pages/people/network.json.ts 在建置時產生，座標已算好。
import { NodeDrag } from "./node-drag";

type Data = {
  years: number[];
  taxa: string[];
  r: number;
  nodes: [string, string, number, number, number, number, number, number][];
  edges: [number, number, number, number, number][];
};
type Node = { id: string; name: string; count: number; first: number; last: number; taxon: number; x: number; y: number; x0: number; y0: number; nb: number[] };

// 配色跟首頁粒子故事一致（夜間森林）：節點是螢光綠的光點（大小代表篇數，暗色時以加亮混色疊出光暈），
// 合作線是淡綠的細線；選取或滑過的研究者與他的合作線改為琥珀色。不再提供「顏色依⋯」的選項。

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
  let nd: NodeDrag | null = null; // 節點拖曳（資料載入後建立）
  const resetBtn = $<HTMLButtonElement>("#nx-reset");

  const readColors = () => {
    const cs = getComputedStyle(root);
    const v = (k: string) => cs.getPropertyValue(k).trim();
    const bg = v("--bg");
    colors = { bg, text: v("--text"), text2: v("--text-2"), line: v("--line"), accent: v("--accent"), label: v("--label"),
      dark: luminance(bg) < 0.4 };
    if (nodes.length) tint();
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
  const mix = (a: string, b: string, t: number) => {
    const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
    const c = [16, 8, 0].map((s) => Math.round(((pa >> s) & 255) * (1 - t) + ((pb >> s) & 255) * t));
    return `rgb(${c.join(",")})`;
  };
  // 發表越多的人越亮（螢光綠 → 接近白），像故事裡較密集的光點
  let nodeTint: string[] = [];
  const tint = () => {
    const max = Math.log(1 + Math.max(...nodes.map((n) => n.count)));
    nodeTint = nodes.map((n) => mix(colors.dark ? colors.text2 : colors.accent, colors.dark ? colors.accent : colors.text, Math.min(1, Math.log(1 + n.count) / max * 1.2)));
  };

  // ---- 繪製 ----
  const resize = () => {
    const r = canvas.getBoundingClientRect();
    dpr = Math.min(2, window.devicePixelRatio || 1);
    W = r.width; H = r.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    dirty = true;
  };
  /** 依可見節點的分布（去掉頭尾 2% 的離群點）縮放到填滿畫面：回傳目標縮放與畫面中心的世界座標 */
  const fitTarget = () => {
    const vis = nodes.filter(visible);
    if (!vis.length) return null;
    const q = (arr: number[], t: number) => arr[Math.min(arr.length - 1, Math.max(0, Math.floor(arr.length * t)))];
    const xs = vis.map((n) => n.x).sort((a, b) => a - b), ys = vis.map((n) => n.y).sort((a, b) => a - b);
    const x0 = q(xs, 0.02), x1 = q(xs, 0.98), y0 = q(ys, 0.02), y1 = q(ys, 0.98);
    return { s: Math.min((W - 60) / Math.max(0.05, x1 - x0), (H - 60) / Math.max(0.05, y1 - y0)), cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
  };
  const fit = () => { const t = fitTarget(); if (t) setView(t.s, t.cx, t.cy); };
  /** 直接把畫面中心對到世界座標 (cx, cy)、縮放為 s */
  const setView = (s: number, cx: number, cy: number) => { scale = s; ox = W / 2 - cx * s; oy = H / 2 - cy * s; dirty = true; };

  // ---- 平滑縮放（＋／－、回到全圖、跳到某人）：約 300 ms、ease-out cubic；縮放以對數內插、畫面中心以線性內插 ----
  // 滾輪與雙指縮放本來就是連續的，維持即時；使用者一拖曳或滾輪就中斷動畫。偏好減少動態時直接跳到目標。
  let zoomAnim: { s0: number; cx0: number; cy0: number; s1: number; cx1: number; cy1: number; t0: number } | null = null;
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
  /** 目前（或動畫結束時）的畫面：縮放與中心的世界座標 */
  const viewTarget = () => zoomAnim ? { s: zoomAnim.s1, cx: zoomAnim.cx1, cy: zoomAnim.cy1 } : { s: scale, cx: (W / 2 - ox) / scale, cy: (H / 2 - oy) / scale };
  const zoomTo = (s: number, cx: number, cy: number) => {
    if (reduceMotion.matches) { zoomAnim = null; setView(s, cx, cy); return; }
    zoomAnim = { s0: scale, cx0: (W / 2 - ox) / scale, cy0: (H / 2 - oy) / scale, s1: s, cx1: cx, cy1: cy, t0: performance.now() };
  };
  const stepZoom = (now: number) => {
    if (!zoomAnim) return;
    const a = zoomAnim, t = Math.min(1, (now - a.t0) / 300), e = 1 - (1 - t) ** 3;
    setView(a.s0 * (a.s1 / a.s0) ** e, a.cx0 + (a.cx1 - a.cx0) * e, a.cy0 + (a.cy1 - a.cy0) * e);
    if (t >= 1) zoomAnim = null;
  };
  const sx = (n: Node) => n.x * scale + ox;
  const sy = (n: Node) => n.y * scale + oy;

  const draw = () => {
    if (!dirty) return;
    dirty = false;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = colors.bg;
    ctx.fillRect(0, 0, W, H);
    // 中央一層很淡的螢光，像故事區的背景
    const g = ctx.createRadialGradient(W / 2, H * 0.45, 0, W / 2, H * 0.45, Math.max(W, H) * 0.65);
    g.addColorStop(0, mix(colors.bg, colors.accent, colors.dark ? 0.07 : 0.05)); g.addColorStop(1, colors.bg);
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    // 暗色：線與光點用加亮混色，密集處自然變亮
    const glow = colors.dark;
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
      ctx.globalAlpha = hot ? 0.9 : nbSet ? 0.04 : Math.min(glow ? 0.24 : 0.5, (glow ? 0.035 : 0.1) + w * 0.035);
      ctx.strokeStyle = hot ? colors.label : glow ? colors.accent : colors.text2;
      ctx.globalCompositeOperation = glow && !hot ? "lighter" : "source-over";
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
      const dim = nbSet && !nbSet.has(i), r = radius(n);
      const c = i === focus ? colors.label : nodeTint[i];
      if (glow && !dim) {
        // 光暈：較大、很淡的一圈，以加亮混色疊上
        ctx.globalCompositeOperation = "lighter";
        ctx.globalAlpha = i === focus ? 0.3 : 0.11;
        ctx.fillStyle = c;
        ctx.beginPath(); ctx.arc(x, y, r * 1.8 + 2, 0, Math.PI * 2); ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
      ctx.globalAlpha = dim ? 0.14 : 1;
      ctx.fillStyle = c;
      ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
      if (i === focus) { ctx.strokeStyle = colors.text; ctx.lineWidth = 1.5; ctx.stroke(); }
    }
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
    // 固定的節點：外圍一圈琥珀色虛線環，右上角一顆小圖釘點
    if (nd && (nd.pinned.size || nd.dragging >= 0)) {
      ctx.strokeStyle = colors.label; ctx.fillStyle = colors.label; ctx.lineWidth = 1.2;
      for (const i of nd.dragging >= 0 ? new Set([...nd.pinned, nd.dragging]) : nd.pinned) {
        const n = nodes[i];
        if (!visible(n)) continue;
        const x = sx(n), y = sy(n), r = radius(n);
        ctx.setLineDash([2.5, 2]);
        ctx.beginPath(); ctx.arc(x, y, r + 3.5, 0, Math.PI * 2); ctx.stroke();
        ctx.setLineDash([]);
        const px = x + (r + 3.5) * 0.71, py = y - (r + 3.5) * 0.71;
        ctx.beginPath(); ctx.arc(px, py, 2.6, 0, Math.PI * 2);
        ctx.lineWidth = 1.5; ctx.strokeStyle = colors.bg; ctx.stroke(); ctx.fill();
        ctx.strokeStyle = colors.label; ctx.lineWidth = 1.2;
      }
    }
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
  const loop = (now: number) => {
    stepZoom(now);
    if (nd?.busy && nd.step(now, 0.03 / scale)) dirty = true;
    draw();
    requestAnimationFrame(loop);
  };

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
    const tx = n.taxon >= 0 ? root.dataset[`t${data.taxa[n.taxon]}`] ?? data.taxa[n.taxon] : "";
    tip.textContent = `${n.name}・${n.count} 篇・${data.years[n.first]}–${data.years[n.last]}${tx ? `・多研究${tx}` : ""}`;
    tip.style.left = `${Math.min(W - 160, mx + 12)}px`; tip.style.top = `${my + 12}px`;
    tip.hidden = false;
  };
  const zoomToNode = (n: Node) => zoomTo(Math.max(viewTarget().s, baseScale * 3), n.x, n.y);
  const select = (i: number, zoomTo = false) => {
    selected = i;
    dirty = true;
    if (i < 0) { panel.hidden = true; history.replaceState(null, "", location.pathname + location.search); return; }
    const n = nodes[i];
    if (zoomTo) zoomToNode(n);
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

  // 指標拖曳有三種模式：pan＝滑鼠拖背景平移、tap＝觸控單指（交給瀏覽器捲動頁面，只用來點選）、node＝拖節點。
  // 滑鼠在節點上按下、移動超過 3 px 才開始拖節點（沒移動就是點一下選取）；觸控要在節點上長按約 300 ms。
  type Drag = { id: number; x: number; y: number; ox: number; oy: number; moved: boolean; mode: "pan" | "tap" | "node";
    node: number; active: boolean; dx: number; dy: number; touch: boolean };
  let drag: Drag | null = null;
  let longPress = 0;
  let lastTap = { i: -1, t: 0 };
  const wheelHint = $<HTMLElement>("#nx-wheel");
  // Esc 關閉側欄
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) { select(-1); canvas.focus(); } });
  const pointers = new Map<number, { x: number; y: number }>();
  let pinch: { d: number; scale: number; cx: number; cy: number; ox: number; oy: number } | null = null;
  const local = (e: MouseEvent) => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const cursor = (c: string) => { if (canvas.style.cursor !== c) canvas.style.cursor = c; };
  const startNodeDrag = () => {
    if (!drag || !nd) return;
    drag.mode = "node"; drag.active = true;
    nd.grab(drag.node);
    hover = drag.node; tip.hidden = true; cursor("grabbing"); dirty = true;
  };
  /** 結束節點拖曳：有移動就固定在原地，沒移動（例如長按後直接放開）就不固定 */
  const endNodeDrag = (d: Drag) => {
    nd!.release(d.moved);
    if (d.moved) status.textContent = `已把 ${nodes[d.node].name} 移到新位置並固定，雙擊可取消固定`;
    dirty = true;
  };
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    const [x, y] = local(e);
    pointers.set(e.pointerId, { x, y });
    zoomAnim = null;
    clearTimeout(longPress);
    // 觸控：單指交給瀏覽器捲動頁面（只用來點選），雙指才縮放、移動關係圖
    const touch = e.pointerType === "touch";
    if (pointers.size === 2) {
      if (drag?.mode === "node" && drag.active) endNodeDrag(drag);
      const [p, q] = [...pointers.values()];
      pinch = { d: Math.hypot(p.x - q.x, p.y - q.y), scale, cx: (p.x + q.x) / 2, cy: (p.y + q.y) / 2, ox, oy };
      drag = null;
      return;
    }
    if (pointers.size > 2) return;
    const i = nodes.length ? pick(x, y) : -1;
    const n = nodes[i];
    drag = { id: e.pointerId, x, y, ox, oy, moved: false, mode: touch ? "tap" : i >= 0 ? "node" : "pan", node: i, active: false,
      dx: n ? n.x - (x - ox) / scale : 0, dy: n ? n.y - (y - oy) / scale : 0, touch };
    // 觸控：在節點上長按約 300 ms（期間沒有移動）才開始拖曳節點
    if (touch && i >= 0) longPress = window.setTimeout(() => {
      if (drag && drag.id === e.pointerId && !drag.moved && !pinch) startNodeDrag();
    }, 300);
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
      if (e.pointerId !== drag.id) return;
      const dist = Math.abs(x - drag.x) + Math.abs(y - drag.y);
      if (drag.mode === "node") {
        if (!drag.active && dist > 3) startNodeDrag();
        if (drag.active) {
          if (dist > 3) drag.moved = true;
          nd!.moveTo(drag.node, (x - ox) / scale + drag.dx, (y - oy) / scale + drag.dy);
          dirty = true;
        }
        return;
      }
      if (dist > (drag.mode === "pan" ? 3 : 10)) { drag.moved = true; clearTimeout(longPress); }
      if (drag.mode !== "pan") return;
      ox = drag.ox + x - drag.x; oy = drag.oy + y - drag.y; dirty = true; tip.hidden = true; return;
    }
    const i = pick(x, y);
    if (i !== hover) { hover = i; dirty = true; }
    // 游標：節點上是「抓」（可拖曳節點、點一下選取），背景是「移動」（拖曳平移整張圖）
    cursor(i >= 0 ? "grab" : "move");
    showTip(i, x, y);
  });
  const up = (e: PointerEvent) => {
    pointers.delete(e.pointerId);
    clearTimeout(longPress);
    if (pinch && pointers.size < 2) { pinch = null; drag = null; return; }
    if (!drag || e.pointerId !== drag.id) return;
    const d = drag;
    drag = null;
    if (d.mode === "node" && d.active) { endNodeDrag(d); cursor("grab"); if (d.moved) return; }
    // 拖曳過、或瀏覽器接手捲動（pointercancel）都不算點選
    if (d.moved || e.type === "pointercancel") return;
    const [x, y] = local(e);
    const i = pick(x, y);
    // 觸控沒有可靠的 dblclick：自己判斷在同一個節點上連點兩下
    if (d.touch && i >= 0 && lastTap.i === i && e.timeStamp - lastTap.t < 350 && nd?.unpin(i)) {
      lastTap = { i: -1, t: 0 }; status.textContent = `已取消固定 ${nodes[i].name}`; return;
    }
    lastTap = { i, t: e.timeStamp };
    select(i);
  };
  canvas.addEventListener("pointerup", up);
  canvas.addEventListener("pointercancel", up);
  canvas.addEventListener("pointerleave", () => { if (drag) return; hover = -1; tip.hidden = true; dirty = true; });
  // 雙擊固定的節點：取消固定，節點以動畫回到原位
  canvas.addEventListener("dblclick", (e) => {
    const [x, y] = local(e);
    const i = pick(x, y);
    if (i >= 0 && nd?.unpin(i)) status.textContent = `已取消固定 ${nodes[i].name}`;
  });
  // 觸控拖曳節點時不讓頁面跟著捲動，長按也不跳出選單
  canvas.addEventListener("touchmove", (e) => { if (drag?.mode === "node" && drag.active) e.preventDefault(); }, { passive: false });
  canvas.addEventListener("contextmenu", (e) => { if (drag?.mode === "node") e.preventDefault(); });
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
    zoomAnim = null;
    const [x, y] = local(e);
    const k = Math.exp(-e.deltaY * 0.0015);
    const ns = Math.max(baseScale / 3, Math.min(baseScale * 40, scale * k));
    ox = x - (x - ox) * (ns / scale); oy = y - (y - oy) * (ns / scale); scale = ns; dirty = true;
  }, { passive: false });
  // 按鈕縮放以畫面中心為準；連按時從上一次的目標接著算
  const zoomBy = (k: number) => { const t = viewTarget(); zoomTo(Math.max(baseScale / 3, Math.min(baseScale * 40, t.s * k)), t.cx, t.cy); };
  $<HTMLButtonElement>("#nx-in").addEventListener("click", () => zoomBy(1.4));
  $<HTMLButtonElement>("#nx-out").addEventListener("click", () => zoomBy(1 / 1.4));
  $<HTMLButtonElement>("#nx-fit").addEventListener("click", () => { const t = fitTarget(); if (t) zoomTo(t.s, t.cx, t.cy); select(-1); });
  resetBtn.addEventListener("click", () => { nd?.reset(); status.textContent = "已重設佈局，所有節點回到原位"; });
  for (const el of [minN, minW, yFrom, yTo]) el.addEventListener("change", () => { dirty = true; updateCount(); });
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

  fetch(root.dataset.src!).then((r) => r.json()).then((d: Data) => {
    data = d;
    nodes = d.nodes.map(([id, name, count, first, last, taxon, x, y]) => ({ id, name, count, first, last, taxon, x, y, x0: x, y0: y, nb: [] }));
    for (const [i, j] of d.edges) { nodes[i].nb.push(j); nodes[j].nb.push(i); }
    nd = new NodeDrag(nodes, nodes.map((n) => n.nb), (anyMoved) => { resetBtn.hidden = !anyMoved; });
    order = nodes.map((_, i) => i).sort((a, b) => nodes[b].count - nodes[a].count);
    for (const [i, y] of d.years.entries()) { yFrom.add(new Option(String(y), String(i))); yTo.add(new Option(String(y), String(i))); }
    yFrom.value = "0"; yTo.value = String(d.years.length - 1);
    readFilters(); readColors(); resize(); fit(); baseScale = scale; updateCount();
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
    requestAnimationFrame(loop);
  }).catch(() => { status.textContent = "資料載入失敗，請重新整理頁面。"; });
}
