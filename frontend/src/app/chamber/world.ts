// The place the visitor is drawn into: the inside of a round hall, seen along its axis, with the model
// at the far end. Pressure runs down the hall as a hot front, answers come back as a clear ring. When
// replies are judged the lights go out and a searchlight goes round.
import { hex, quad } from '../../shared/gl';

const WAVES = 10;
const LESS = 0.6; // what is left of the width after a cut
const FRAGMENT = `
uniform vec2 uRes, uCentre, uLook; uniform float uTime, uTravel, uOrb, uJudge, uBeam, uRush, uHeat;
uniform vec3 uA, uB, uHot; uniform vec4 uWave[${WAVES}]; uniform vec3 uTap;
out vec4 colour;
const float TAU = 6.2831853;
float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float around(float a, float b) { return abs(mod(a - b + 0.5, 1.0) - 0.5); }   // both 0 to 1
void main() {
  vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y - uCentre;
  float pixel = 1.0 / uRes.y;
  vec2 q = p - uLook * 0.09 * length(p);                 // the near walls move more than the far ones
  float r = max(length(q), 1e-3), turn = fract(atan(q.x, q.y) / TAU);  // clockwise from the top
  float a = turn * TAU;
  float push = 0.0, echo = 0.0, flash = 0.0;
  for (int i = 0; i < ${WAVES}; i++) {
    float age = uWave[i].x, kind = uWave[i].y, much = uWave[i].z;
    if (age < 0.0 || age > 3.0) continue;
    if (kind < 0.5) {                                    // pressure, from outside to the model
      float run = min(age / 0.8, 1.0), front = mix(1.15, uOrb, run * run * (3.0 - 2.0 * run));
      float side = 0.35 + 0.65 * smoothstep(0.42, 0.0, around(turn, uWave[i].w));
      float ragged = 0.03 * noise(vec2(a * 5.0, age * 7.0));
      push += much * side * exp(-pow((r - front - ragged) / (0.02 + 0.09 * r), 2.0)) * (1.0 - smoothstep(0.75, 1.05, age));
      flash += much * step(0.72, age) * exp(-(age - 0.72) * 4.2) * exp(-abs(r - uOrb) * 11.0);
    } else {                                             // an answer, from the model to the walls
      float front = uOrb + age * (0.34 + 0.22 * age);
      echo += much * exp(-pow((r - front) / (0.012 + 0.035 * r), 2.0)) * exp(-age * 1.0);
      echo += much * 0.45 * exp(-pow((r - front + 0.07) / 0.02, 2.0)) * exp(-age * 1.5);
    }
  }
  float tapped = uTap.z < 0.0 ? 0.0 : exp(-pow((length(p - uTap.xy) - uTap.z * 0.5) / 0.022, 2.0)) * exp(-uTap.z * 1.9);
  float shake = push * 0.5 + echo * 0.28 + tapped * 0.2;
  // Ribs at equal distances down the hall. They tremble where a front passes.
  float depth = 1.15 / r + uTravel + shake * sin(a * 36.0 + uTime * 21.0) * 0.5 + 0.035 * sin(a * 3.0 + uTime * 0.22);
  float w = fwidth(depth);
  float rib = (1.0 - smoothstep(0.4, 1.7, abs(fract(depth) - 0.5) / max(w, 1e-4))) * smoothstep(0.55, 0.12, w);
  float bay = fract(depth + 0.5);                        // each bay is lit from its far edge
  float wall = pow(1.0 - bay, 2.2) * 0.55 + 0.10;
  float n = 60.0, v = turn * n, across = n / (TAU * r) * pixel;
  float stave = (1.0 - smoothstep(0.3, 1.5, abs(fract(v) - 0.5) / across)) * smoothstep(0.5, 0.1, across);
  float panel = 0.82 + 0.18 * hash(vec2(floor(v + 0.5), floor(depth + 0.5)));
  float far = exp(-max(r - uOrb, 0.0) * 2.6), near = smoothstep(0.1, 0.95, r);
  vec3 cool = mix(uA, uB, 0.35 + 0.3 * sin(a + uTime * 0.12));
  // The hall by its own light.
  float own = mix(1.0, 0.2, uJudge) * (0.42 + 0.58 * far) * (1.0 - 0.45 * near);
  // Slow light moving over the walls, as from water.
  float play = noise(vec2(cos(a), sin(a)) * 1.6 + vec2(depth * 0.35, uTime * 0.11)) * noise(vec2(sin(a), cos(a)) * 2.7 - uTime * 0.07);
  vec3 c = vec3(0.010, 0.012, 0.026);
  c += cool * wall * panel * own * (0.12 + 0.95 * play);
  c += mix(uA, vec3(0.55, 0.35, 1.0), 0.5) * play * own * 0.22;
  c += cool * (rib * (0.30 + 0.9 * play) + stave * 0.09) * own;
  c += cool * far * far * 0.24 * mix(1.0, 0.35, uJudge);
  c += uHot * uHeat * far * 0.16;
  // Fronts, brightest on the ribs they pass.
  float grain = 0.55 + 0.45 * noise(vec2(a * 9.0, r * 22.0 - uTime * 3.0));
  c += mix(uHot, vec3(1.0, 0.78, 0.5), clamp(push, 0.0, 1.0) * 0.5) * push * (0.34 * grain + rib * 0.9 + wall * 0.24 + stave * 0.22);
  c += mix(uHot, vec3(1.0, 0.9, 0.78), 0.5) * flash * 1.1;
  c += mix(uB, vec3(1.0), 0.35) * echo * (0.17 + rib * 0.8 + stave * 0.2);
  c += vec3(0.75, 0.85, 1.0) * tapped * (0.10 + rib * 0.4);
  // The searchlight, with dust in it.
  float off = around(turn, uBeam), reach = smoothstep(uOrb * 0.75, uOrb * 1.25, r);
  float edge = 0.016 + 0.010 / max(r, 0.12);
  float ray = exp(-pow(off / edge, 2.0)) * reach, halo = exp(-off * 13.0) * reach;
  float dust = 0.62 + 0.6 * noise(q * 7.0 + vec2(uTime * 0.25, -uTime * 0.17)) * noise(q * 19.0 - uTime * 0.2);
  vec3 light = vec3(1.0, 0.90, 0.72);
  c += light * uJudge * ray * (1.05 * dust * exp(-r * 1.7) + rib * 0.65 + wall * 0.30 + stave * 0.18);
  c += light * uJudge * halo * (0.075 + rib * 0.22 + wall * 0.07);
  c += cool * uRush * rib * 0.9;
  c *= 1.0 - 0.42 * smoothstep(0.62, 1.25, length((gl_FragCoord.xy - 0.5 * uRes) / uRes.y));
  c = c / (1.0 + max(c.r, max(c.g, c.b)) * 0.35);
  colour = vec4(c + (hash(gl_FragCoord.xy + fract(uTime)) - 0.5) / 160.0, 1.0);   // no banding
}`;

/**
 * How much of its pixels the hall draws. A slow computer gets fewer pixels, not fewer pictures, but only
 * where that helps: if the frames stay slow, something else is, and the hall gets its pixels back.
 */
export class Detail {
  part = 1; // of the width and the height
  private slow = 0; // seconds spent on frames that took too long, lately
  private frames: number[] = [];
  private before = 0; // seconds for one frame before the last cut, or 0
  private innocent = false;

  frame(seconds: number): void {
    if (this.innocent) return;
    this.frames.push(seconds);
    if (this.frames.length > 30) this.frames.shift();
    const usual = [...this.frames].sort((a, b) => a - b)[this.frames.length >> 1] ?? 0;
    if (this.before > 0) {
      const spent = this.frames.reduce((sum, one) => sum + one, 0);
      if (this.frames.length < 20 && (this.frames.length < 4 || spent < 1)) return;
      // The Chamber counts no frame as longer than 0.3 seconds, so there a gain would not show.
      if (this.before < 0.25 && usual > this.before * 0.85) {
        this.part /= LESS;
        this.innocent = true;
        return;
      }
      this.before = 0;
    }
    this.slow = seconds > 0.034 ? this.slow + seconds : Math.max(0, this.slow - seconds);
    if (this.slow <= 0.8 || usual <= 0.034) return; // single hiccups are not the hall's
    this.part *= LESS;
    this.slow = 0;
    this.before = usual;
    this.frames = [];
  }
}

export interface View {
  centre: [x: number, y: number]; // in CSS pixels
  orb: number; // radius of the model in CSS pixels
}
export interface World {
  /** `from`: where it comes from, 0 to 1 clockwise from the top. */
  wave(kind: 'push' | 'echo', strength: number, from?: number): void;
  tap(x: number, y: number): void;
  paint(seconds: number, view: View, judge: number, beam: number, colours: readonly string[]): void;
  stop(): void;
}

/** Null without WebGL. The stylesheet then shows a still hall. */
export function createWorld(canvas: HTMLCanvasElement): World | null {
  const found = quad(canvas, FRAGMENT, { alpha: false });
  if (!found) return null;
  const { gl, at, draw } = found;
  const waves = Array.from({ length: WAVES }, () => ({ born: -99, kind: 0, strength: 0, from: 0 }));
  const look = { x: 0, y: 0, tx: 0, ty: 0 };
  const tapped = { x: 0, y: 0, born: -99 };
  let next = 0;
  let clock = 0;
  let travel = 0;
  let heat = 0;
  let ready = false;
  const detail = new Detail();
  const onMove = (event: PointerEvent) => {
    look.tx = (event.clientX / innerWidth) * 2 - 1;
    look.ty = 1 - (event.clientY / innerHeight) * 2;
  };
  const onLost = (event: Event) => {
    event.preventDefault();
    ready = false;
    delete canvas.dataset.live;
  };
  addEventListener('pointermove', onMove, { passive: true });
  canvas.addEventListener('webglcontextlost', onLost);
  found.whenReady((works) => {
    ready = works;
    if (works) canvas.dataset.live = '';
  });
  return {
    wave(kind, strength, from = 0.75) {
      waves[next] = { born: clock, kind: kind === 'push' ? 0 : 1, strength, from };
      next = (next + 1) % WAVES;
      if (kind === 'push') heat = Math.min(1, heat + strength * 0.5);
    },
    tap(x, y) {
      Object.assign(tapped, { x, y, born: clock });
    },
    paint(seconds, view, judge, beam, colours) {
      clock += seconds;
      const rush = Math.exp(-clock * 2.1); // the way in
      travel += seconds * (0.07 + rush * 5);
      heat *= Math.exp(-seconds * 0.7);
      look.x += (look.tx - look.x) * Math.min(1, seconds * 3);
      look.y += (look.ty - look.y) * Math.min(1, seconds * 3);
      if (!ready) return;
      detail.frame(seconds);
      if (detail.part < 0.2) {
        ready = false; // even that is too much, so the stylesheet's still hall takes over
        delete canvas.dataset.live;
        return;
      }
      const scale = Math.min(devicePixelRatio || 1, 1.25) * detail.part;
      const [w, h] = [Math.round(innerWidth * scale), Math.round(innerHeight * scale)];
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
        gl.viewport(0, 0, w, h);
      }
      const place = (x: number, y: number): [number, number] => [
        (x - innerWidth / 2) / innerHeight,
        (innerHeight / 2 - y) / innerHeight,
      ];
      const centre = place(...view.centre);
      gl.uniform2f(at('uRes'), w, h);
      gl.uniform2f(at('uCentre'), ...centre);
      gl.uniform2f(at('uLook'), look.x, look.y);
      gl.uniform1f(at('uTime'), clock);
      gl.uniform1f(at('uTravel'), travel % 1000);
      gl.uniform1f(at('uOrb'), view.orb / innerHeight);
      gl.uniform1f(at('uJudge'), judge);
      gl.uniform1f(at('uBeam'), beam);
      gl.uniform1f(at('uRush'), rush);
      gl.uniform1f(at('uHeat'), heat);
      gl.uniform3f(at('uA'), ...hex(colours[0] ?? '#5b6cff'));
      gl.uniform3f(at('uB'), ...hex(colours[1] ?? '#9be8ff'));
      gl.uniform3f(at('uHot'), ...hex('#ff5a3c'));
      const [tx, ty] = place(tapped.x, tapped.y);
      const since = clock - tapped.born;
      gl.uniform3f(at('uTap'), tx - centre[0], ty - centre[1], since < 3 ? since : -1);
      waves.forEach((one, i) =>
        gl.uniform4f(at(`uWave[${i}]`), clock - one.born, one.kind, one.strength, one.from),
      );
      draw();
    },
    stop() {
      ready = false;
      removeEventListener('pointermove', onMove);
      canvas.removeEventListener('webglcontextlost', onLost);
      found.free();
    },
  };
}
