// The echo field: a few sources send out rings that interfere, drawn as fine contour lines over
// soft colour. Pressure speeds them up and turns teal to coral. A tap sends a ripple.
import { hex, quad, type Colour } from './gl';
import { onPrefs, prefs } from './prefs';

const FRAGMENT = `
uniform vec2 uRes; uniform float uTime, uPressure, uLines, uTint, uDark, uQuiet; uniform vec2 uPointer;
uniform vec3 uInk, uA, uB, uC, uHot; uniform vec4 uRipple[4];
out vec4 colour;
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453); }
void main() {
  vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
  float aspect = uRes.x / uRes.y, t = uTime;
  vec2 drift = uPointer * 0.03;
  vec2 s0 = vec2( aspect * 0.42 + 0.05 * sin(t * 0.11),  0.40 + 0.06 * cos(t * 0.09)) + drift;
  vec2 s1 = vec2(-aspect * 0.46 + 0.06 * cos(t * 0.07), -0.44 + 0.05 * sin(t * 0.13)) - drift;
  vec2 s2 = vec2( aspect * 0.16 + 0.10 * sin(t * 0.05), -0.62 + 0.06 * cos(t * 0.08)) + drift * 2.0;
  vec2 q = p + uPressure * 0.012 * vec2(sin(p.y * 19.0 + t * 2.3), cos(p.x * 17.0 - t * 2.1));
  float d0 = length(q - s0), d1 = length(q - s1), d2 = length(q - s2);
  float w = 1.0 + uPressure * 0.6;
  float h = sin(d0 * 7.0 * w - t * 0.34) / (1.0 + d0 * 1.1)
          + sin(d1 * 6.0 * w - t * 0.28) / (1.0 + d1 * 1.1)
          + 0.7 * sin(d2 * 8.0 * w - t * 0.38) / (1.0 + d2 * 1.6);
  float glow = 0.0;
  for (int i = 0; i < 4; i++) {
    float age = uRipple[i].z; if (age < 0.0 || age > 4.0) continue;
    float d = length(p - uRipple[i].xy), front = d - age * 0.42;
    float ring = exp(-front * front * 90.0) * exp(-age * 1.1) * uRipple[i].w;
    h += ring * 0.9 * sin(front * 34.0); glow += ring;
  }
  float v = h * 5.0;
  float line = 1.0 - smoothstep(0.35, 1.25, abs(fract(v) - 0.5) / max(fwidth(v), 1e-4));
  // Quietest in the middle, where the text is.
  float edge = mix(1.0, smoothstep(0.16, 0.85, length(p * vec2(0.62 / max(aspect, 0.6), 0.85) * 1.7)), uQuiet);
  float a = line * uLines * edge * (0.75 + glow * 2.5);
  vec3 ink = mix(uInk, uHot, clamp(uPressure * 0.85, 0.0, 1.0));
  float b0 = exp(-d0 * d0 * 2.4), b1 = exp(-d1 * d1 * 2.0), b2 = exp(-d2 * d2 * 2.6);
  vec3 c0 = mix(uA, uHot, uPressure), c1 = mix(uB, uHot, uPressure * 0.6), c2 = mix(uC, uHot, uPressure * 0.9);
  float ba = (b0 + b1 + b2 * 0.8) * uTint * (1.0 + uPressure * 0.45) * mix(1.0, edge * 0.7 + 0.3, uQuiet);
  vec3 bc = (c0 * b0 + c1 * b1 + c2 * b2 * 0.8) / max(b0 + b1 + b2 * 0.8, 1e-4);
  ba = clamp(ba + (hash(gl_FragCoord.xy) - 0.5) / 90.0, 0.0, 0.9); // no banding
  colour = vec4(bc * ba * (1.0 - a) + ink * a, ba * (1.0 - a) + a);
}`;

const LIGHT = { ink: '#1f6f66', a: '#63d8c6', b: '#a9b4ff', c: '#ffc6a3', hot: '#f0604c' };
const DARK = { ink: '#7fe8d8', a: '#0f7f78', b: '#3f3aa8', c: '#7a3a52', hot: '#ff6a55' };

export interface FieldOptions {
  lines?: number; // how strong the contour lines are, 0 to 1
  tint?: number;
  quiet?: number; // how much the middle is cleared for text
  fps?: number;
}

export interface Field {
  live: boolean;
  setPressure(pressure: number): void;
  ripple(clientX: number, clientY: number, strength?: number): void;
  rest(resting: boolean): void; // something covers it, so it need not be drawn
  stop(): void;
}

const NONE: Field = {
  live: false,
  setPressure: () => {},
  ripple: () => {},
  rest: () => {},
  stop: () => {},
};

export function startField(canvas: HTMLCanvasElement, options: FieldOptions = {}): Field {
  const { lines = 0.3, tint = 0.4, quiet = 1, fps = 60 } = options;
  const found = quad(canvas, FRAGMENT);
  if (!found) return NONE;
  const { gl, at, draw } = found;

  const ripples = Array.from({ length: 4 }, () => ({ x: 0, y: 0, born: -99, strength: 0 }));
  const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
  let next = 0;
  let clock = 20; // seconds the field has moved, not wall time, so it never jumps
  let last = 0;
  let pressure = 0;
  let target = 0;
  let frame = 0;
  let dead = false;
  let resting = false;
  let ready = false; // until then the CSS gradient is shown

  const place = (x: number, y: number): [number, number] => [
    (x - innerWidth / 2) / innerHeight,
    (innerHeight / 2 - y) / innerHeight,
  ];

  function resize() {
    const scale = Math.min(devicePixelRatio || 1, innerWidth < 720 ? 1.25 : 1.5);
    canvas.width = Math.round(innerWidth * scale);
    canvas.height = Math.round(innerHeight * scale);
    gl.viewport(0, 0, canvas.width, canvas.height);
  }

  function colours() {
    const set = prefs().dark ? DARK : LIGHT;
    const put = (name: string, value: Colour) => gl.uniform3f(at(name), ...value);
    put('uInk', hex(set.ink));
    put('uA', hex(set.a));
    put('uB', hex(set.b));
    put('uC', hex(set.c));
    put('uHot', hex(set.hot));
    gl.uniform1f(at('uLines'), lines * (prefs().dark ? 0.75 : 1));
    gl.uniform1f(at('uTint'), tint);
    gl.uniform1f(at('uQuiet'), quiet);
  }

  function paint() {
    gl.uniform2f(at('uRes'), canvas.width, canvas.height);
    gl.uniform1f(at('uTime'), clock);
    gl.uniform1f(at('uPressure'), pressure);
    gl.uniform2f(at('uPointer'), pointer.x, pointer.y);
    ripples.forEach((r, i) =>
      gl.uniform4f(at(`uRipple[${i}]`), r.x, r.y, clock - r.born, r.strength),
    );
    draw();
  }

  function still() {
    pressure = target;
    paint();
  }

  function loop(now: number) {
    frame = requestAnimationFrame(loop);
    if (now - last < 1000 / fps - 3) return;
    const step = Math.min((now - last) / 1000, 0.05);
    last = now;
    pressure += (target - pressure) * Math.min(1, step * 4);
    clock += step * (1 + pressure * 2.4);
    pointer.x += (pointer.tx - pointer.x) * 0.05;
    pointer.y += (pointer.ty - pointer.y) * 0.05;
    paint();
  }

  function run() {
    cancelAnimationFrame(frame);
    frame = 0;
    if (dead || !ready) return;
    if (prefs().calm) still();
    else if (!document.hidden && !resting) frame = requestAnimationFrame(loop);
  }

  const onResize = () => {
    if (!ready) return;
    resize();
    if (!frame) still();
  };
  const onMove = (event: PointerEvent) => {
    [pointer.tx, pointer.ty] = place(event.clientX, event.clientY);
  };
  const onLost = (event: Event) => {
    event.preventDefault();
    dead = true;
    delete canvas.dataset.live; // the CSS gradient takes over
    run();
  };
  const unsubscribe = onPrefs(() => {
    if (dead || !ready) return;
    colours();
    run();
  });
  addEventListener('resize', onResize);
  addEventListener('pointermove', onMove, { passive: true });
  document.addEventListener('visibilitychange', run);
  canvas.addEventListener('webglcontextlost', onLost);
  found.whenReady((works) => {
    if (dead) return;
    if (!works) {
      dead = true;
      return;
    }
    ready = true;
    canvas.dataset.live = '';
    resize();
    colours();
    run();
  });

  return {
    live: true,
    setPressure(value) {
      target = Math.min(1, Math.max(0, value));
      if (!frame && !dead && ready && !document.hidden) still();
    },
    ripple(x, y, strength = 1) {
      if (prefs().calm) return;
      const [px, py] = place(x, y);
      ripples[next] = { x: px, y: py, born: clock, strength };
      next = (next + 1) % ripples.length;
    },
    rest(value) {
      resting = value;
      run();
    },
    stop() {
      dead = true;
      cancelAnimationFrame(frame);
      unsubscribe();
      removeEventListener('resize', onResize);
      removeEventListener('pointermove', onMove);
      document.removeEventListener('visibilitychange', run);
      canvas.removeEventListener('webglcontextlost', onLost);
      found.free();
    },
  };
}
