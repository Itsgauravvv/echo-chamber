// The string: a taut line that sags under load and rings when touched, and two loose ends once it
// breaks. Lengths are in pixels, time in seconds.
const NODES = 81;
const STEP = 1 / 300;
const MOST_STEPS = 12;
const WAVE = 0.1; // how fast a wave runs; the wave equation needs it below 1
const GRAVITY = 2600;

export class Rope {
  readonly x = new Float32Array(NODES);
  readonly y = new Float32Array(NODES);
  /** Where the load hangs, as a share of the width. */
  readonly loadAt: number;
  broken = false;
  private readonly px = new Float32Array(NODES);
  private readonly py = new Float32Array(NODES);
  private readonly u = new Float32Array(NODES); // distance from rest, while whole
  private readonly v = new Float32Array(NODES);
  private readonly split: number;
  private width = 1;
  private top = 0;
  private sag = 0;
  private owed = 0; // time not yet played

  constructor(loadAt = 0.68) {
    this.loadAt = loadAt;
    this.split = Math.round(loadAt * (NODES - 1));
  }

  get nodes() {
    return NODES;
  }
  /** The last node of the left part once broken. */
  get cut() {
    return this.split;
  }

  /** Where the string is fixed and how far it sags. */
  place(width: number, top: number, sag: number) {
    const sagged = sag - this.sag;
    this.width = width;
    this.top = top;
    this.sag = sag;
    if (this.broken) return;
    // The string lags behind a change of load, and so swings into it.
    for (let i = 1; i < NODES - 1; i++) this.u[i] = (this.u[i] ?? 0) - sagged * this.shape(i) * 0.6;
    this.follow();
  }

  /** Rest shape, 1 at the load: two nearly straight sides, like a loaded wire. */
  private shape(i: number): number {
    const s = i / (NODES - 1);
    const side = s < this.loadAt ? s / this.loadAt : (1 - s) / (1 - this.loadAt);
    return Math.sin((side * Math.PI) / 2) * 0.35 + side * 0.65;
  }

  private follow() {
    for (let i = 0; i < NODES; i++) {
      this.x[i] = (i / (NODES - 1)) * this.width;
      this.y[i] = this.top + this.sag * this.shape(i) + (this.u[i] ?? 0);
    }
  }

  /** Push the string near a point, as a finger or a gust would. */
  pluck(x: number, speed: number) {
    const at = (x / this.width) * (NODES - 1);
    const push = Math.max(-1400, Math.min(1400, speed));
    for (let i = 1; i < NODES - 1; i++) {
      const near = Math.exp(-((i - at) ** 2) / 14);
      if (this.broken) this.py[i] = (this.py[i] ?? 0) - push * near * 0.006;
      else this.v[i] = (this.v[i] ?? 0) + push * near;
    }
  }

  snap() {
    if (this.broken) return;
    this.broken = true;
    for (let i = 0; i < NODES; i++) {
      // The ends whip away from the break.
      const away = i <= this.split ? -1 : 1;
      const near = Math.exp(-Math.abs(i - this.split) / 9);
      this.px[i] = (this.x[i] ?? 0) - away * near * 9;
      this.py[i] = (this.y[i] ?? 0) + near * 7;
    }
  }

  mend() {
    if (!this.broken) return;
    this.broken = false;
    this.u.fill(0);
    this.v.fill(0);
    this.follow();
  }

  /** Swing or ring for a moment, always in equal steps: steps that vary with the frame rate feed
   * energy into the string until it thrashes. */
  step(seconds: number) {
    this.owed = Math.min(this.owed + seconds, MOST_STEPS * STEP);
    for (; this.owed >= STEP; this.owed -= STEP) {
      if (this.broken) this.swing();
      else this.ring();
    }
    if (!this.broken) this.follow();
  }

  /** Skip ahead to rest, for a still picture. */
  settle() {
    if (this.broken) {
      for (let n = 0; n < 1200; n++) this.swing(0.97);
      return;
    }
    this.u.fill(0);
    this.v.fill(0);
    this.follow();
  }

  private ring() {
    const { u, v } = this;
    for (let i = 1; i < NODES - 1; i++) {
      const bend = (u[i - 1] ?? 0) + (u[i + 1] ?? 0) - 2 * (u[i] ?? 0);
      v[i] = ((v[i] ?? 0) + (bend * WAVE) / STEP) * (1 - 2.4 * STEP);
    }
    for (let i = 1; i < NODES - 1; i++) {
      u[i] = Math.max(-160, Math.min(160, (u[i] ?? 0) + (v[i] ?? 0) * STEP));
    }
  }

  private swing(keep = 0.9975) {
    const { x, y, px, py } = this;
    const last = NODES - 1;
    for (let i = 1; i < last; i++) {
      const nx = (x[i] ?? 0) + ((x[i] ?? 0) - (px[i] ?? 0)) * keep;
      const ny = (y[i] ?? 0) + ((y[i] ?? 0) - (py[i] ?? 0)) * keep + GRAVITY * STEP * STEP;
      px[i] = x[i] ?? 0;
      py[i] = y[i] ?? 0;
      x[i] = nx;
      y[i] = ny;
    }
    const rest = this.width / last;
    for (let pass = 0; pass < 14; pass++) {
      for (let i = 0; i < last; i++) {
        if (i === this.split) continue; // the break
        const dx = (x[i + 1] ?? 0) - (x[i] ?? 0);
        const dy = (y[i + 1] ?? 0) - (y[i] ?? 0);
        const length = Math.hypot(dx, dy) || 1;
        const fix = (length - rest) / length / 2;
        x[i] = (x[i] ?? 0) + dx * fix;
        y[i] = (y[i] ?? 0) + dy * fix;
        x[i + 1] = (x[i + 1] ?? 0) - dx * fix;
        y[i + 1] = (y[i + 1] ?? 0) - dy * fix;
      }
      x[0] = 0;
      y[0] = this.top;
      x[last] = this.width;
      y[last] = this.top;
    }
  }
}
