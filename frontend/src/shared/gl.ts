// The little WebGL both pages need: one shader over one rectangle.
export interface Quad {
  gl: WebGL2RenderingContext;
  at(name: string): WebGLUniformLocation | null;
  draw(): void;
  free(): void;
  /** Compiling can take a second on a phone. Nothing may be drawn or set before this answers. */
  whenReady(then: (works: boolean) => void): void;
}

const VERTEX = `#version 300 es
void main() {
  vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

export function quad(
  canvas: HTMLCanvasElement,
  fragment: string,
  options: WebGLContextAttributes = {},
): Quad | null {
  let gl: WebGL2RenderingContext | null;
  try {
    gl = canvas.getContext('webgl2', {
      alpha: true,
      premultipliedAlpha: true,
      antialias: false,
      depth: false,
      powerPreference: 'low-power',
      ...options,
    });
  } catch {
    return null;
  }
  if (!gl) return null;
  const program = gl.createProgram();
  for (const [kind, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, `#version 300 es\nprecision highp float;\n${fragment}`],
  ] as const) {
    const shader = gl.createShader(kind);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  // Asking for the result makes the page wait for it, unless this says that it is there.
  const parallel = gl.getExtension('KHR_parallel_shader_compile');
  let freed = false;
  const found = new Map<string, WebGLUniformLocation | null>();
  const context = gl;
  return {
    gl,
    at(name) {
      if (!found.has(name)) found.set(name, context.getUniformLocation(program, name));
      return found.get(name) ?? null;
    },
    draw: () => context.drawArrays(context.TRIANGLES, 0, 3),
    free() {
      freed = true;
      context.getExtension('WEBGL_lose_context')?.loseContext();
    },
    whenReady(then) {
      const look = () => {
        if (freed) return;
        if (context.isContextLost()) return then(false);
        if (parallel && !context.getProgramParameter(program, parallel.COMPLETION_STATUS_KHR)) {
          setTimeout(look, 30);
          return;
        }
        const works = !!context.getProgramParameter(program, context.LINK_STATUS);
        if (works) context.useProgram(program);
        else console.error('shader:', context.getProgramInfoLog(program));
        then(works);
      };
      look();
    },
  };
}

export type Colour = readonly [number, number, number];

export const hex = (text: string): Colour => {
  const n = parseInt(text.slice(1), 16);
  return [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
};
