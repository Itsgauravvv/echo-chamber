// The name at the end of the page. Its letters give way under the pointer and stand up again, and
// each echo repeats that a little later.
import type { Field } from '../shared/field';
import { onPrefs, prefs } from '../shared/prefs';

const ECHOES = 3;
const LAG = 0.09; // seconds between one echo and the next
const STEP = 1 / 120;
const KEPT = Math.round((LAG * ECHOES) / STEP) + 1;

/** How far each letter is pressed down: springs, with a memory for the echoes. */
export class Letters {
  private readonly at: Float32Array;
  private readonly speed: Float32Array;
  private readonly push: Float32Array;
  private readonly past: Float32Array[];
  private now = 0;
  private owed = 0;

  constructor(readonly count: number) {
    this.at = new Float32Array(count);
    this.speed = new Float32Array(count);
    this.push = new Float32Array(count);
    this.past = Array.from({ length: KEPT }, () => new Float32Array(count));
  }

  /** From 0, untouched, to 1, pressed as hard as possible. */
  press(letter: number, how: number) {
    if (letter < this.count) this.push[letter] = Math.max(0, Math.min(1, how));
  }
  release() {
    this.push.fill(0);
  }

  /** The state of a letter, or of its echo. */
  of(letter: number, echo = 0): number {
    const back = Math.round((echo * LAG) / STEP);
    return this.past[(this.now - back + KEPT) % KEPT]?.[letter] ?? 0;
  }

  /** In equal steps, so that the frame rate changes nothing. False once all is still. */
  step(seconds: number): boolean {
    this.owed = Math.min(this.owed + seconds, 0.1);
    for (; this.owed >= STEP; this.owed -= STEP) {
      this.now = (this.now + 1) % KEPT;
      for (let i = 0; i < this.count; i++) {
        const at = this.at[i] ?? 0;
        const pull = ((this.push[i] ?? 0) - at) * 210 - (this.speed[i] ?? 0) * 13;
        this.speed[i] = (this.speed[i] ?? 0) + pull * STEP;
        this.at[i] = at + (this.speed[i] ?? 0) * STEP;
      }
      this.past[this.now]?.set(this.at);
    }
    return (
      this.push.some((n) => n > 0) ||
      this.speed.some((n) => Math.abs(n) > 0.002) ||
      this.past.some((then) => then.some((n) => Math.abs(n) > 0.001))
    );
  }
}

export function signName(name: HTMLElement, field: Field) {
  const text = name.textContent.trim();
  const layer = (hidden: boolean) => {
    const line = document.createElement('span');
    if (hidden) line.className = 'echo';
    line.setAttribute('aria-hidden', 'true');
    line.append(
      ...[...text].map((letter) =>
        Object.assign(document.createElement('b'), { textContent: letter }),
      ),
    );
    return line;
  };
  const spoken = Object.assign(document.createElement('span'), {
    className: 'unseen',
    textContent: text,
  });
  // The furthest echo first, so that nearer ones lie over it.
  const echoes = Array.from({ length: ECHOES }, () => layer(true));
  const front = layer(false);
  name.replaceChildren(...echoes, front, spoken);
  const layers = [front, ...echoes.toReversed()].map((line) => [
    ...line.querySelectorAll<HTMLElement>('b'),
  ]);
  const letters = new Letters(text.length);
  let frame = 0;
  let last = 0;
  let seen = false;

  function draw() {
    layers.forEach((line, echo) =>
      line.forEach((letter, i) => {
        const p = letters.of(i, echo);
        letter.style.transform = `translateY(${(echo * (0.1 + p * 0.05)).toFixed(4)}em) scale(${(1 + p * 0.07).toFixed(4)}, ${(1 - p * 0.42).toFixed(4)})`;
      }),
    );
  }
  function loop(now: number) {
    const moving = letters.step(Math.min((now - last) / 1000, 1 / 20));
    last = now;
    draw();
    frame = moving && seen && !document.hidden ? requestAnimationFrame(loop) : 0;
  }
  function run() {
    if (frame || !seen || prefs().calm) return;
    last = performance.now();
    frame = requestAnimationFrame(loop);
  }
  function rest() {
    cancelAnimationFrame(frame);
    frame = 0;
    letters.release();
    for (const line of layers) for (const letter of line) letter.style.transform = '';
  }

  /** The pointer leans on the letters around it. */
  function lean(x: number) {
    const reach = front.offsetWidth / 7;
    front.querySelectorAll<HTMLElement>('b').forEach((letter, i) => {
      const middle =
        front.getBoundingClientRect().left + letter.offsetLeft + letter.offsetWidth / 2;
      letters.press(i, Math.exp(-(((x - middle) / reach) ** 2)) - 0.02);
    });
    run();
  }
  name.addEventListener('pointermove', (event) => lean(event.clientX), { passive: true });
  name.addEventListener('pointerdown', (event) => {
    if (prefs().calm) return;
    lean(event.clientX);
    field.ripple(event.clientX, event.clientY, 1.6);
  });
  for (const over of ['pointerleave', 'pointerup', 'pointercancel']) {
    name.addEventListener(over, () => letters.release());
  }

  /** Once, as it comes into view: a push that runs through the whole name. */
  function wave() {
    if (prefs().calm) return;
    [...text].forEach((_, i) => {
      setTimeout(() => {
        letters.press(i, 1);
        run();
        setTimeout(() => letters.press(i, 0), 130);
      }, i * 55);
    });
  }
  let greeted = false;
  new IntersectionObserver(
    ([entry]) => {
      seen = !!entry?.isIntersecting;
      if (seen && !greeted) {
        greeted = true;
        wave();
      } else run();
    },
    { threshold: 0.4 },
  ).observe(name);
  document.addEventListener('visibilitychange', run);
  onPrefs(() => (prefs().calm ? rest() : run()));
}
