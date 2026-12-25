// Draws the string and the orb resting on it, over the page.
import type { Field } from '../shared/field';
import { createOrb, HOUSE } from '../shared/orb';
import { onPrefs, prefs } from '../shared/prefs';
import { Rope } from './rope';

export interface Pose {
  shown: boolean;
  top: number; // of the string's ends, from the top of the window
  sag: number;
  load: number; // 0 to 1
  broken: boolean;
  orb: number; // diameter
}

const mix = (a: readonly number[], b: readonly number[], t: number) =>
  a.map((v, i) => Math.round(v + ((b[i] ?? 0) - v) * t));
const HOLD = [18, 164, 143];
const STRAIN = [242, 166, 60];
const CAVE = [238, 90, 74];

export function startSpecimen(lines: HTMLCanvasElement, ball: HTMLCanvasElement, field: Field) {
  const pen = lines.getContext('2d');
  const orb = createOrb(ball, HOUSE);
  const rope = new Rope(innerWidth < 720 ? 0.7 : 0.68);
  let pose: Pose = { shown: false, top: 0, sag: 0, load: 0, broken: false, orb: 200 };
  let frame = 0;
  let last = 0;
  let size = 0; // of the orb, as drawn
  let fall = { y: 0, v: 0, x: 0 };
  let hand: { x: number; y: number } | null = null;

  function resize() {
    const scale = Math.min(devicePixelRatio || 1, 2);
    lines.width = innerWidth * scale;
    lines.height = innerHeight * scale;
    pen?.setTransform(scale, 0, 0, scale, 0, 0);
  }

  function trace(from: number, to: number) {
    if (!pen) return;
    pen.beginPath();
    pen.moveTo(rope.x[from] ?? 0, rope.y[from] ?? 0);
    for (let i = from + 1; i < to; i++) {
      const x = rope.x[i] ?? 0;
      const y = rope.y[i] ?? 0;
      pen.quadraticCurveTo(x, y, (x + (rope.x[i + 1] ?? x)) / 2, (y + (rope.y[i + 1] ?? y)) / 2);
    }
    pen.lineTo(rope.x[to] ?? 0, rope.y[to] ?? 0);
  }

  function draw() {
    if (!pen) return;
    pen.clearRect(0, 0, innerWidth, innerHeight);
    const { load, broken } = pose;
    const [r, g, b] = broken
      ? CAVE
      : load < 0.6
        ? mix(HOLD, STRAIN, (load / 0.6) ** 2)
        : mix(STRAIN, CAVE, (load - 0.6) / 0.4);
    pen.lineCap = 'round';
    const parts = broken
      ? ([
          [0, rope.cut],
          [rope.cut + 1, rope.nodes - 1],
        ] as const)
      : ([[0, rope.nodes - 1]] as const);
    for (const [from, to] of parts) {
      trace(from, to);
      for (const [width, alpha] of [
        [16, 0.05],
        [8, 0.1],
        [3.4 - load * 1.2, 1],
      ] as const) {
        pen.lineWidth = width;
        pen.strokeStyle = `rgb(${r} ${g} ${b} / ${alpha})`;
        pen.stroke();
      }
      pen.lineWidth = 0.9; // light along the top
      pen.strokeStyle = 'rgb(255 255 255 / 0.55)';
      pen.stroke();
    }
    const seat = rope.cut;
    const x = (pose.broken ? fall.x : (rope.x[seat] ?? 0)) - size / 2;
    const y = pose.broken ? fall.y : (rope.y[seat] ?? 0) - size + 3;
    ball.style.transform = `translate3d(${x}px, ${y}px, 0) scale(${size / Math.max(ball.offsetWidth, 1)})`;
    ball.style.visibility = y > innerHeight + 40 ? 'hidden' : 'visible';
  }

  function still() {
    size = pose.orb;
    rope.place(innerWidth, pose.top, pose.sag);
    rope.settle();
    fall = { x: 0, y: innerHeight * 3, v: 0 };
    draw();
  }

  function loop(now: number) {
    frame = requestAnimationFrame(loop);
    const dt = Math.min((now - last) / 1000, 1 / 30);
    last = now;
    size += (pose.orb - size) * Math.min(1, dt * 6);
    // Under load the string trembles.
    if (!pose.broken && pose.load > 0.3 && Math.random() < pose.load * 0.35) {
      rope.pluck(Math.random() * innerWidth, (Math.random() - 0.5) * 420 * pose.load);
    }
    rope.step(dt);
    if (pose.broken) {
      fall.v += 2400 * dt;
      fall.y += fall.v * dt;
    }
    draw();
  }

  function run() {
    cancelAnimationFrame(frame);
    frame = 0;
    orb.setActive(pose.shown);
    if (!pose.shown) {
      pen?.clearRect(0, 0, innerWidth, innerHeight);
      ball.style.visibility = 'hidden';
      return;
    }
    if (prefs().calm) still();
    else if (!document.hidden) {
      last = performance.now();
      frame = requestAnimationFrame(loop);
    }
  }

  addEventListener('resize', () => {
    resize();
    if (!frame) run();
  });
  document.addEventListener('visibilitychange', run);
  onPrefs(run);
  // The string is touched when the pointer crosses it.
  addEventListener(
    'pointermove',
    (event) => {
      orb.setLight((event.clientX / innerWidth - 0.5) * 3, (0.5 - event.clientY / innerHeight) * 3);
      const before = hand;
      hand = { x: event.clientX, y: event.clientY };
      if (!before || !frame) return;
      const i = Math.round((hand.x / innerWidth) * (rope.nodes - 1));
      const line = rope.y[Math.max(0, Math.min(rope.nodes - 1, i))] ?? 0;
      const crossed = (before.y - line) * (hand.y - line) <= 0 || Math.abs(hand.y - line) < 7;
      if (crossed && before.y !== hand.y) {
        rope.pluck(hand.x, (hand.y - before.y) * 60);
        if (Math.abs(hand.y - before.y) > 5) field.ripple(hand.x, line, 0.35);
      }
    },
    { passive: true },
  );
  resize();

  return {
    set(next: Pose) {
      const before = pose;
      pose = next;
      if (next.shown && !before.shown) size = next.orb;
      rope.place(innerWidth, next.top, next.sag);
      if (next.broken && !rope.broken) {
        const x = rope.x[rope.cut] ?? 0;
        const y = rope.y[rope.cut] ?? 0;
        fall = { x, y: y - size, v: -260 };
        rope.snap();
        if (next.shown && before.shown) field.ripple(x, y, 2.4);
      } else if (!next.broken) rope.mend();
      orb.setPressure(next.broken ? 1 : next.load * 0.85);
      if (next.shown !== before.shown || !frame) run();
    },
    /** For taps on a phone, which never cross the string. */
    tap(x: number, y: number) {
      const i = Math.round((x / innerWidth) * (rope.nodes - 1));
      if (Math.abs((rope.y[i] ?? 0) - y) < 60) rope.pluck(x, 900);
    },
  };
}
