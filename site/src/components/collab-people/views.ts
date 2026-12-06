// 合作關係圖頁（瀏覽器端）：四個分頁的切換（記在網址 ?view=…），以及合作矩陣、世代弧線圖的滑過高亮。
// 滑過的資訊框由全站的 ChartTip 處理（SVG <title>），這裡只負責高亮。

/**
 * 分頁：role=tablist／tab／tabpanel，左右方向鍵、Home／End 切換（自動啟用）。
 * 網路圖是預設分頁，網址不帶 ?view；它的研究者深層連結（#id，explorer.ts 寫入與讀取）只在網路圖分頁保留：
 * 切到其他分頁時先記下、從網址拿掉，切回來再放回去。
 * 網路圖分頁隱藏時用 [data-off]（見 views.css）而不是 hidden，畫布尺寸不變，切回來不必重新計算大小。
 */
export function initViews(list: HTMLElement) {
  const tabs = [...list.querySelectorAll<HTMLButtonElement>('[role="tab"]')];
  const panels = tabs.map((t) => document.getElementById(t.getAttribute("aria-controls") ?? ""));
  if (!tabs.length || panels.some((p) => !p)) return;
  let savedHash = "";

  const apply = (i: number) => {
    tabs.forEach((t, k) => {
      const on = k === i, p = panels[k]!;
      t.setAttribute("aria-selected", String(on));
      t.tabIndex = on ? 0 : -1;
      if (p.hasAttribute("data-keep")) { p.toggleAttribute("data-off", !on); p.toggleAttribute("inert", !on); }
      else p.hidden = !on;
    });
  };
  const writeUrl = (i: number) => {
    const u = new URL(location.href);
    if (i === 0) { u.searchParams.delete("view"); u.hash = savedHash; }
    else { if (u.searchParams.get("view") === null) savedHash = u.hash; u.hash = ""; u.searchParams.set("view", tabs[i].dataset.view!); }
    history.replaceState(history.state, "", u);
  };

  const want = new URLSearchParams(location.search).get("view");
  let cur = Math.max(0, tabs.findIndex((t) => t.dataset.view === want));
  apply(cur);
  if (cur !== 0 && location.hash) { savedHash = location.hash; history.replaceState(history.state, "", location.pathname + location.search); }
  list.hidden = false;

  const select = (i: number, focus = false) => {
    if (i !== cur) { cur = i; apply(i); writeUrl(i); }
    if (focus) tabs[i].focus();
  };
  tabs.forEach((t, i) => t.addEventListener("click", () => select(i)));
  list.addEventListener("keydown", (e) => {
    const k = tabs.indexOf(document.activeElement as HTMLButtonElement);
    if (k < 0) return;
    const n = tabs.length;
    const j = e.key === "ArrowRight" ? (k + 1) % n : e.key === "ArrowLeft" ? (k - 1 + n) % n : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : -1;
    if (j < 0) return;
    e.preventDefault();
    select(j, true);
  });
}

/** 合作矩陣：滑過格子（或聚焦左側姓名）時，用兩條琥珀色帶標出整列與整欄，並加亮兩人的姓名 */
export function initMatrix(svg: SVGSVGElement) {
  const x0 = +svg.dataset.x0!, y0 = +svg.dataset.y0!, c = +svg.dataset.c!;
  const bandR = svg.querySelector<SVGRectElement>('[data-band="r"]')!;
  const bandC = svg.querySelector<SVGRectElement>('[data-band="c"]')!;
  const rows = [...svg.querySelectorAll<SVGElement>(".m-rows a")];
  const cols = [...svg.querySelectorAll<SVGElement>(".m-cols text")];
  let lit: Element[] = [];
  const clear = () => { svg.classList.remove("hl"); for (const e of lit) e.classList.remove("on"); lit = []; };
  const show = (r: number, col: number) => {
    clear();
    svg.classList.add("hl");
    bandR.setAttribute("y", String(y0 + r * c));
    bandC.setAttribute("x", String(x0 + col * c));
    lit = [rows[r], cols[col]].filter(Boolean);
    for (const e of lit) e.classList.add("on");
  };
  const at = (t: EventTarget | null): [number, number] | null => {
    if (!(t instanceof Element)) return null;
    const cell = t.closest(".m-c, .m-d");
    if (cell) return [Math.floor((+cell.getAttribute("y")! - y0) / c), Math.floor((+cell.getAttribute("x")! - x0) / c)];
    const a = t.closest<SVGElement>(".m-rows a");
    if (a) { const i = +a.dataset.i!; return [i, i]; }
    return null;
  };
  svg.addEventListener("pointerover", (e) => { const rc = at(e.target); if (rc) show(rc[0], rc[1]); else clear(); });
  svg.addEventListener("pointerleave", clear);
  svg.addEventListener("focusin", (e) => { const rc = at(e.target); if (rc) show(rc[0], rc[1]); });
  svg.addEventListener("focusout", clear);
}

/** 世代弧線圖：滑過（或聚焦）某人只亮他的弧線與合作對象；滑過弧線只亮那一條與兩端的人 */
export function initArcs(svg: SVGSVGElement) {
  const arcs = [...svg.querySelectorAll<SVGPathElement>(".a-arcs path")].map((el) => ({ el, a: +el.dataset.a!, b: +el.dataset.b! }));
  const nodes = [...svg.querySelectorAll<SVGElement>(".a-n")];
  let lit: Element[] = [];
  const clear = () => { svg.classList.remove("focus"); for (const e of lit) e.classList.remove("on"); lit = []; };
  const light = (els: (Element | undefined)[]) => {
    clear();
    svg.classList.add("focus");
    lit = els.filter((e): e is Element => !!e);
    for (const e of lit) e.classList.add("on");
  };
  const node = (i: number) => light([nodes[i], ...arcs.filter((x) => x.a === i || x.b === i).flatMap((x) => [x.el, nodes[x.a === i ? x.b : x.a]])]);
  const over = (t: EventTarget | null) => {
    if (!(t instanceof Element)) return clear();
    const n = t.closest<SVGElement>(".a-n");
    if (n) return node(+n.dataset.i!);
    const p = t.closest(".a-arcs path");
    const arc = p && arcs.find((x) => x.el === p);
    if (arc) return light([arc.el, nodes[arc.a], nodes[arc.b]]);
    clear();
  };
  svg.addEventListener("pointerover", (e) => over(e.target));
  svg.addEventListener("pointerleave", clear);
  svg.addEventListener("focusin", (e) => over(e.target));
  svg.addEventListener("focusout", clear);
}
