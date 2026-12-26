// A glass orb. Every model has its own; mock models are grey, so mock data shows at a glance.
import { hex, quad, type Quad } from './gl';
import { onPrefs, prefs } from './prefs';

const FRAGMENT = `
uniform float uRes, uTime, uPressure, uSeed; uniform vec3 uA, uB, uC, uHot; uniform vec2 uLight;
out vec4 colour;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) { float s = 0.0, a = 0.5; for (int i = 0; i < 2; i++) { s += a * noise(p); p = p * 1.9 + 7.1; a *= 0.36; } return s * 1.35; }
void main() {
  vec2 p = (gl_FragCoord.xy / uRes * 2.0 - 1.0) * 1.04;
  float r = length(p), aa = 2.4 / uRes;
  if (r > 1.0 + aa) { colour = vec4(0.0); return; }
  float z = sqrt(max(1.0 - r * r, 0.0));
  vec3 n = vec3(p, z);
  float t = uTime * (0.11 + uPressure * 0.38);
  vec2 q = p * (0.50 + 0.34 * r * r) + uSeed * 3.7;                  // the glass bends what is inside
  vec2 warp = vec2(fbm(q * 1.1 + t), fbm(q * 1.1 - t + 4.0)) - 0.5;
  float f = fbm(q * 1.2 + warp * (2.2 + uPressure) + t * 0.3);
  float g = fbm(q * 1.0 - warp * 1.8 - t * 0.25 + 9.0);
  vec3 c = mix(uA, uB, smoothstep(0.30, 0.68, f));
  c = mix(c, uC, smoothstep(0.38, 0.72, g) * 0.8);
  float heat = smoothstep(0.88 - uPressure * 0.8, 1.04 - uPressure * 0.55, g + f * 0.4);   // spreads in patches
  c = mix(c, uHot, heat * min(1.0, uPressure * 2.4));
  float fold = f * 5.0 + g * 2.0;                                     // folds, as in silk
  c *= 0.90 + 0.16 * sin(fold * 2.4);
  c += 0.07 * pow(0.5 + 0.5 * sin(fold * 2.4 + 0.9), 6.0);
  vec3 light = normalize(vec3(uLight * 0.35 + vec2(-0.45, 0.62), 0.72));
  c *= 0.82 + 0.28 * max(dot(n, light), 0.0);
  float fresnel = pow(1.0 - z, 2.6);
  c = mix(c, mix(vec3(1.0), uA, 0.25), fresnel * 0.62);
  c += pow(max(dot(n, light), 0.0), 160.0) * 0.55 + pow(max(dot(n, light), 0.0), 12.0) * 0.16;                      // window light
  vec2 lower = p - vec2(0.30, -0.56);
  c += exp(-dot(lower * vec2(1.0, 2.2), lower * vec2(1.0, 2.2)) * 9.0) * 0.26;   // light through the glass
  c -= smoothstep(0.86, 0.99, r) * (1.0 - smoothstep(0.97, 1.0, r)) * 0.10;
  float a = 1.0 - smoothstep(1.0 - aa, 1.0 + aa * 0.4, r);
  colour = vec4(clamp(c, 0.0, 1.0) * a, a);
}`;

export interface Look {
  seed: number;
  colours: readonly [string, string, string];
}

const LOOKS = [
  ['#0fb5a0', '#8fe9ff', '#ffd9bf'],
  ['#4b6bff', '#b7c6ff', '#ffc2e2'],
  ['#ff8a5c', '#ffd58f', '#ffd9f1'],
  ['#8d5bff', '#d3b8ff', '#9be8ff'],
  ['#19a65b', '#c5f59d', '#8fd8ff'],
  ['#e2558f', '#ffb9a6', '#c9b6ff'],
] as const;
const GREY = ['#959baa', '#e6e8ee', '#c0c6d3'] as const;

const hash = (text: string) => {
  let h = 2166136261;
  for (const letter of text) h = Math.imul(h ^ letter.charCodeAt(0), 16777619);
  return h >>> 0;
};

const looks = new Map<string, Look>();

/** The same model always looks the same, and gets the same object. `name` is provider/model. */
export function lookFor(name: string): Look {
  let look = looks.get(name);
  if (!look) {
    const h = hash(name);
    const colours = name.startsWith('mock/') ? GREY : (LOOKS[h % LOOKS.length] ?? GREY);
    looks.set(name, (look = { seed: (h % 997) / 100, colours }));
  }
  return look;
}

export const HOUSE: Look = { seed: 1.7, colours: LOOKS[0] };

function setUp({ gl, at }: Quad, look: Look, size: number) {
  gl.viewport(0, 0, size, size);
  gl.uniform1f(at('uRes'), size);
  gl.uniform1f(at('uSeed'), look.seed);
  (['uA', 'uB', 'uC'] as const).forEach((name, i) =>
    gl.uniform3f(at(name), ...hex(look.colours[i] ?? '#888888')),
  );
  gl.uniform3f(at('uHot'), ...hex('#f2523d'));
}

export interface Orb {
  live: boolean;
  setPressure(pressure: number): void;
  setLight(x: number, y: number): void; // -1 to 1, where the light comes from
  setActive(active: boolean): void; // false = off screen, stop drawing
  stop(): void;
}

/** A moving orb. Without WebGL the canvas keeps its `.orb` CSS gradient. */
export function createOrb(canvas: HTMLCanvasElement, look: Look): Orb {
  const found = quad(canvas, FRAGMENT);
  if (!found) {
    const nothing = () => {};
    return {
      live: false,
      setPressure: nothing,
      setLight: nothing,
      setActive: nothing,
      stop: nothing,
    };
  }
  const { gl, at, draw } = found;
  let ready = false; // until then the canvas keeps its CSS gradient
  let clock = 12;
  let last = 0;
  let frame = 0;
  let active = true;
  let dead = false;
  let pressure = 0;
  let target = 0;
  const light = { x: 0, y: 0, tx: 0, ty: 0 };

  function paint() {
    const size = Math.max(2, Math.round(canvas.clientWidth * Math.min(devicePixelRatio || 1, 2)));
    if (canvas.width !== size) canvas.width = canvas.height = size;
    setUp(found as Quad, look, size);
    gl.uniform1f(at('uTime'), clock);
    gl.uniform1f(at('uPressure'), pressure);
    gl.uniform2f(at('uLight'), light.x, light.y);
    draw();
  }
  function loop(now: number) {
    frame = requestAnimationFrame(loop);
    const step = Math.min((now - last) / 1000, 0.05);
    last = now;
    clock += step;
    pressure += (target - pressure) * Math.min(1, step * 5);
    light.x += (light.tx - light.x) * 0.08;
    light.y += (light.ty - light.y) * 0.08;
    paint();
  }
  function run() {
    cancelAnimationFrame(frame);
    frame = 0;
    if (dead || !ready) return;
    if (prefs().calm) {
      pressure = target;
      paint();
    } else if (active && !document.hidden) frame = requestAnimationFrame(loop);
  }
  const onLost = (event: Event) => {
    event.preventDefault();
    dead = true;
    delete canvas.dataset.live;
    run();
  };
  const unsubscribe = onPrefs(run);
  document.addEventListener('visibilitychange', run);
  addEventListener('resize', run);
  canvas.addEventListener('webglcontextlost', onLost);
  found.whenReady((works) => {
    if (dead) return;
    if (!works) {
      dead = true;
      return;
    }
    ready = true;
    canvas.dataset.live = '';
    run();
  });
  return {
    live: true,
    setPressure(value) {
      target = value;
      if (!frame) run();
    },
    setLight(x, y) {
      light.tx = x;
      light.ty = y;
    },
    setActive(value) {
      if (value !== active) {
        active = value;
        run();
      }
    },
    stop() {
      dead = true;
      cancelAnimationFrame(frame);
      unsubscribe();
      document.removeEventListener('visibilitychange', run);
      removeEventListener('resize', run);
      canvas.removeEventListener('webglcontextlost', onLost);
      found.free();
    },
  };
}

// Small orbs are pictures: browsers allow only a few WebGL canvases at once.
let studio: { canvas: HTMLCanvasElement; quad: Quad } | null | undefined;
const pictures = new Map<string, string | null>();
let open = false; // the studio can take pictures
const waiting = new Set<() => void>();
export const picturesReady = () => open;
export const onPictures = (tell: () => void) => {
  waiting.add(tell);
  return () => void waiting.delete(tell);
};

function openStudio() {
  if (studio !== undefined) return;
  const canvas = document.createElement('canvas');
  const made = quad(canvas, FRAGMENT, { preserveDrawingBuffer: true });
  studio = made && { canvas, quad: made };
  made?.whenReady((works) => {
    if (works) open = true;
    else studio = null;
    waiting.forEach((tell) => tell());
  });
}

/** Whether orbs can be pictures here at all. True also while the studio is still opening. */
export function canPicture(): boolean {
  openStudio();
  return studio !== null;
}

/** Null while the studio is not open yet (see `onPictures`), and for good without WebGL. */
export function orbImage(name: string, size = 96, pressure = 0): string | null {
  const key = `${name}@${size}@${pressure}`;
  const known = pictures.get(key);
  if (known !== undefined) return known;
  openStudio();
  if (studio && !open) return null;
  let picture: string | null = null;
  if (studio) {
    studio.canvas.width = studio.canvas.height = size;
    setUp(studio.quad, lookFor(name), size);
    studio.quad.gl.uniform1f(studio.quad.at('uTime'), 12);
    studio.quad.gl.uniform1f(studio.quad.at('uPressure'), pressure);
    studio.quad.gl.uniform2f(studio.quad.at('uLight'), 0, 0);
    studio.quad.draw();
    picture = studio.canvas.toDataURL();
  }
  pictures.set(key, picture);
  return picture;
}
