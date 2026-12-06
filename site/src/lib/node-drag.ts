// 網路圖的節點拖曳（合作關係圖 explorer.ts 與研究單位頁的機構網路共用）：
// 拖曳中只對「被拖節點的直接鄰居」跑輕量彈簧模擬——每個鄰居被拉向與被拖節點保持原本的距離，
// 同時有一股較弱的力把它拉回自己的原位（整張圖才不會漂走），並加上阻尼；放開後等鄰居靜止就停。
// 不重算整張圖的佈局。被拖過的節點固定在放下的位置（pinned）；取消固定或「重設佈局」時以動畫回到原位。
// 這裡只管座標；繪製（Canvas 或 SVG）由呼叫端在 step() 回傳有變動後自行處理。

export type Pt = { x: number; y: number; x0: number; y0: number };

const K_SPRING = 0.14; // 鄰居維持距離的彈力
const K_HOME = 0.012; // 拉回原位的力（弱）
const DAMP = 0.78; // 每格的速度保留比例
const HOME_MS = 450; // 回到原位的動畫時間

const reduceMotion = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
const easeOut = (t: number) => 1 - (1 - t) ** 3;

export class NodeDrag {
  /** 固定（被拖過、放下）的節點 */
  readonly pinned = new Set<number>();
  /** 目前不在原位的節點 */
  readonly moved = new Set<number>();
  /** 上次 step()／moveTo() 之後座標有變動的節點（SVG 用來只更新這些元素；呼叫端處理完自行清空） */
  readonly changed = new Set<number>();
  /** 正在拖曳的節點，沒有時為 -1 */
  dragging = -1;
  private sim = new Map<number, { c: number; rest: number; vx: number; vy: number }>();
  private anims = new Map<number, { fx: number; fy: number; t0: number }>();
  private wasMoved = false;

  constructor(
    private pts: Pt[],
    private nb: number[][],
    /** 「有沒有節點離開原位」改變時呼叫（用來顯示／隱藏重設按鈕） */
    private onState?: (anyMoved: boolean) => void,
    /** 每次移動後把座標夾回範圍內（可省略） */
    private clamp?: (p: Pt, i: number) => void,
  ) {}

  /** 還有模擬或動畫在跑（呼叫端據此決定是否繼續 rAF） */
  get busy() { return this.dragging >= 0 || this.sim.size > 0 || this.anims.size > 0; }

  /** 開始拖曳節點 i */
  grab(i: number) {
    this.dragging = i;
    this.anims.delete(i);
    this.sim.delete(i);
    this.moved.add(i);
    this.follow(i);
    this.notify();
  }
  /** 拖曳中把節點移到 (x, y)（世界座標） */
  moveTo(i: number, x: number, y: number) {
    const p = this.pts[i];
    p.x = x; p.y = y;
    this.clamp?.(p, i);
    this.changed.add(i);
  }
  /** 放開：pin 為 true 時被拖的節點固定在原地；false（其實沒移動）時若原本沒固定就回到原位 */
  release(pin = true) {
    const i = this.dragging;
    this.dragging = -1;
    if (i >= 0) {
      if (pin) this.pinned.add(i);
      else if (!this.pinned.has(i)) this.home(i);
    }
    this.notify();
  }
  /** 取消固定：節點以動畫回到原位，鄰居跟著鬆回去。不是固定的節點回傳 false */
  unpin(i: number) {
    if (!this.pinned.delete(i)) return false;
    this.home(i);
    this.follow(i);
    this.notify();
    return true;
  }
  /** 重設佈局：所有移動過的節點回到原位 */
  reset() {
    this.pinned.clear();
    this.sim.clear();
    this.dragging = -1;
    for (const i of [...this.moved]) this.home(i);
    this.notify();
  }

  /** 讓 c 的直接鄰居（未固定者）開始跟著 c 動 */
  private follow(c: number) {
    const a = this.pts[c];
    for (const j of this.nb[c]) {
      if (j === this.dragging || this.pinned.has(j)) continue;
      const b = this.pts[j];
      this.anims.delete(j);
      const old = this.sim.get(j);
      this.sim.set(j, { c, rest: Math.hypot(b.x0 - a.x0, b.y0 - a.y0), vx: old?.vx ?? 0, vy: old?.vy ?? 0 });
      this.moved.add(j);
    }
  }
  private home(i: number) {
    const p = this.pts[i];
    if (reduceMotion()) { this.snap(i); return; }
    this.anims.set(i, { fx: p.x, fy: p.y, t0: performance.now() });
  }
  private snap(i: number) {
    const p = this.pts[i];
    p.x = p.x0; p.y = p.y0;
    this.moved.delete(i);
    this.changed.add(i);
  }
  private notify() {
    const now = this.moved.size > 0 || this.pinned.size > 0;
    if (now !== this.wasMoved) { this.wasMoved = now; this.onState?.(now); }
  }

  /**
   * 前進一格。eps：速度低於此值（世界座標單位）視為靜止。
   * 回傳是否有座標改變（需要重畫）。
   */
  step(now: number, eps: number) {
    let any = false;
    // 回到原位的動畫
    for (const [i, a] of this.anims) {
      const p = this.pts[i], t = Math.min(1, (now - a.t0) / HOME_MS), e = easeOut(t);
      if (t >= 1) { this.anims.delete(i); this.snap(i); }
      else { p.x = a.fx + (p.x0 - a.fx) * e; p.y = a.fy + (p.y0 - a.fy) * e; this.changed.add(i); }
      any = true;
    }
    // 鄰居的彈簧
    for (const [j, s] of this.sim) {
      const p = this.pts[j], c = this.pts[s.c];
      const dx = p.x - c.x, dy = p.y - c.y, d = Math.hypot(dx, dy) || 1e-9;
      const f = ((s.rest - d) / d) * K_SPRING;
      s.vx = (s.vx + dx * f + (p.x0 - p.x) * K_HOME) * DAMP;
      s.vy = (s.vy + dy * f + (p.y0 - p.y) * K_HOME) * DAMP;
      p.x += s.vx; p.y += s.vy;
      this.clamp?.(p, j);
      this.changed.add(j);
      any = true;
      // 中心節點已放開（也不在動畫中），且這個鄰居幾乎不動了：停止模擬；離原位很近就直接歸位
      const centerBusy = s.c === this.dragging || this.anims.has(s.c);
      if (!centerBusy && Math.hypot(s.vx, s.vy) < eps) {
        this.sim.delete(j);
        if (Math.hypot(p.x - p.x0, p.y - p.y0) < eps * 20) this.snap(j);
      }
    }
    if (any) this.notify();
    return any;
  }
}
