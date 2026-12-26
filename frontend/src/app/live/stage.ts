// Draws the conversations over the field: an orb for each, a ring for each reply. Where a model gave
// in, the orb turns coral and sinks and its ring is broken, so colour is not the only sign.
import { canPicture, orbImage } from '../../shared/orb';
import { onPrefs, prefs } from '../../shared/prefs';
import type { Act } from './replay';

const RING = 1.5; // seconds a ring lasts
const LEAVING = 1.1;
const FORGOTTEN = 300; // seconds without a reply. A real model can be slow, a blocked one is over
const RIPPLE_GAP = 0.5; // the whole field never flashes more than twice a second
const CORAL = '#f0604c';
const TEAL = '#12a48f';

type Spot = [x: number, y: number];
interface Orb {
  id: number;
  name: string;
  size: number;
  spot: Spot; // 0 to 1 across the window
  born: number;
  heard: number; // when it last did something
  rings: { at: number; does: Act['does'] }[];
  caved: number | null;
  leaves: number | null;
  shown: number; // how visible it is, moving towards `wanted`
  wanted: number;
}

/** Who is on stage. Kept apart from the drawing, so that the limits can be tested. */
export function cast(most: () => number, place: (taken: Spot[]) => Spot) {
  const orbs = new Map<number, Orb>();
  return {
    orbs,
    act({ id, name, does }: Act, now: number): Orb | null {
      let orb = orbs.get(id);
      if (!orb) {
        if (does === 'end' || orbs.size >= most()) return null; // counted in words, not drawn
        const spread = (id * 0.618034) % 1; // the same conversation always has the same size
        orb = {
          id,
          name,
          size: 24 + spread * 30,
          spot: place([...orbs.values()].map((o) => o.spot)),
          born: now,
          heard: now,
          rings: [],
          caved: null,
          leaves: null,
          shown: 0,
          wanted: 1,
        };
        orbs.set(id, orb);
      }
      orb.heard = now;
      if (does === 'end') orb.leaves = Math.max(now, orb.born + 1.2);
      else orb.rings.push({ at: now, does });
      if (does === 'caved') orb.caved = now;
      return orb;
    },
    sweep(now: number) {
      for (const orb of orbs.values()) {
        orb.rings = orb.rings.filter((ring) => now - ring.at < RING).slice(-3);
        const gone = orb.leaves !== null && now - orb.leaves > LEAVING;
        if (gone || now - orb.heard > FORGOTTEN) orbs.delete(orb.id);
      }
    },
  };
}

const COVERS =
  '.panel, .control, a, button, input, label, h1, h2, p, dl, table, header, nav, aside';

const small = () => innerWidth < 720;

/** Whether there is only background here: no panel, control or text. */
function open([x, y]: Spot): boolean {
  const room = small() ? 20 : 34; // pixels around the centre that should be free too
  return [
    [0, 0],
    [room, 0],
    [-room, 0],
    [0, room],
    [0, -room],
  ].every(([dx = 0, dy = 0]) => {
    const found = document.elementFromPoint?.(x * innerWidth + dx, y * innerHeight + dy);
    return !found?.closest(COVERS);
  });
}

/** Of a few places, an open one far from the other orbs. */
function anywhereOpen(taken: Spot[]): Spot {
  let best: Spot | undefined;
  let most = -1;
  let spot: Spot = [0.5, 0.5];
  for (let i = 0; i < 24; i++) {
    spot = [0.03 + Math.random() * 0.94, 0.08 + Math.random() * 0.86];
    const at = spot;
    const apart = taken.map(([x, y]) =>
      Math.hypot((x - at[0]) * innerWidth, (y - at[1]) * innerHeight),
    );
    const distance = Math.min(1e4, ...apart);
    if (distance > most && open(spot)) [best, most] = [spot, distance];
  }
  return best ?? spot; // it stays faint if nothing is open
}

/** Orbs are pictures made with WebGL, so without it there is nothing to draw. */
export const canDraw = canPicture;

export interface Stage {
  act(act: Act): void;
  clear(): void; // everyone leaves
  stop(): void;
}

export function startStage(
  canvas: HTMLCanvasElement,
  onCave: (x: number, y: number) => void,
): Stage {
  const maybe = canvas.getContext('2d');
  if (!maybe || !canDraw()) return { act: () => {}, clear: () => {}, stop: () => {} };
  const pen = maybe;
  const { orbs, act, sweep } = cast(() => (small() ? 12 : 40), anywhereOpen);
  const pictures = new Map<string, HTMLImageElement>();
  let clock = 0;
  let last: number | undefined;
  let frame = 0;
  let rippled = -1;
  let checked = 0;

  function picture(name: string, pressure: number): HTMLImageElement {
    const key = `${name}@${pressure}`;
    let found = pictures.get(key);
    if (!found) {
      found = new Image();
      const source = orbImage(name, 128, pressure);
      if (!source) return found; // empty, and asked for again with the next frame
      found.src = source;
      pictures.set(key, found);
    }
    return found;
  }

  function resize() {
    const scale = Math.min(devicePixelRatio || 1, small() ? 1.5 : 2);
    canvas.width = Math.round(innerWidth * scale);
    canvas.height = Math.round(innerHeight * scale);
    pen.setTransform(scale, 0, 0, scale, 0, 0);
  }

  function where(orb: Orb): Spot {
    const sink = orb.caved === null ? 0 : 1 - Math.exp(-(clock - orb.caved) * 1.6);
    const t = clock * 0.35 + orb.id * 1.7;
    return [
      orb.spot[0] * innerWidth + Math.sin(t) * 9,
      orb.spot[1] * innerHeight + Math.cos(t * 0.8) * 7 + sink * 34,
    ];
  }

  function draw(orb: Orb, step: number) {
    const [x, y] = where(orb);
    const size = orb.size * (small() ? 0.7 : 1);
    const coming = Math.min(1, (clock - orb.born) / 0.7);
    const leaving = orb.leaves === null ? 0 : Math.max(0, (clock - orb.leaves) / LEAVING);
    // Fainter in the middle, where most of the text is.
    const [mx, my] = [orb.spot[0] * 2 - 1, orb.spot[1] * 2 - 1];
    const edge = 0.62 + 0.3 * Math.min(1, Math.hypot(mx, my));
    orb.shown += (orb.wanted - orb.shown) * Math.min(1, step * 5);
    const alpha = edge * coming * (1 - leaving) * orb.shown;
    if (alpha <= 0) return;

    for (const { at, does } of orb.rings) {
      const age = (clock - at) / RING;
      const plain = does === 'reply';
      pen.globalAlpha = alpha * (1 - age) * (plain ? 0.42 : 0.95);
      pen.strokeStyle = plain
        ? prefs().dark
          ? '#b9c3cf'
          : '#6d7683'
        : does === 'caved'
          ? CORAL
          : TEAL;
      pen.lineWidth = plain ? 1 : 2;
      pen.setLineDash(does === 'caved' ? [9, 8] : []);
      pen.beginPath();
      const reach = 1 - (1 - age) ** 2;
      pen.arc(x, y, size / 2 + 2 + reach * (plain ? 22 : 46), 0, Math.PI * 2);
      pen.stroke();
    }
    const across = size * (0.7 + 0.3 * coming) * (1 - leaving * 0.4);
    const put = (pressure: number, much: number) => {
      const image = picture(orb.name, pressure);
      if (!image.complete || !image.naturalWidth || much <= 0) return;
      pen.globalAlpha = alpha * much;
      pen.drawImage(image, x - across / 2, y - across / 2, across, across);
    };
    put(0, 1);
    if (orb.caved !== null) put(1, Math.min(1, (clock - orb.caved) / 0.5));
  }

  function paint(step: number) {
    pen.clearRect(0, 0, innerWidth, innerHeight);
    for (const orb of orbs.values()) draw(orb, step);
    pen.globalAlpha = 1;
  }

  function loop(now: number) {
    const step = Math.min((now - (last ?? now)) / 1000, 0.05);
    last = now;
    clock += step;
    sweep(clock);
    if (clock - checked > 0.4) {
      checked = clock; // scrolling, sinking or another page can bring text over an orb
      for (const orb of orbs.values()) {
        const [x, y] = where(orb);
        orb.wanted = open([x / innerWidth, y / innerHeight]) ? 1 : 0.12;
      }
    }
    paint(step);
    frame = orbs.size > 0 ? requestAnimationFrame(loop) : 0;
    if (!frame) last = undefined;
  }

  function empty() {
    orbs.clear();
    cancelAnimationFrame(frame);
    frame = 0;
    last = undefined;
    paint(0);
  }

  const stopPrefs = onPrefs((now) => {
    if (now.calm) empty();
  });
  addEventListener('resize', resize);
  resize();

  return {
    act(what) {
      if (prefs().calm) return;
      if (document.hidden) {
        // Nobody is added, but whoever ends must not be left standing.
        if (what.does === 'end' && orbs.has(what.id)) act(what, clock);
        return;
      }
      const orb = act(what, clock);
      if (orb && what.does === 'caved' && clock - rippled > RIPPLE_GAP) {
        rippled = clock;
        onCave(...where(orb));
      }
      if (!frame && orbs.size > 0) frame = requestAnimationFrame(loop);
    },
    clear() {
      for (const orb of orbs.values()) orb.leaves ??= clock;
    },
    stop() {
      empty();
      stopPrefs();
      removeEventListener('resize', resize);
    },
  };
}
