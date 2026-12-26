import { useEffect, useRef } from 'react';
import { onPrefs, prefs } from '../../shared/prefs';

/** `seconds` since the picture last changed, or null when it should stand still, at rest. */
export type Draw = (
  pen: CanvasRenderingContext2D,
  width: number,
  height: number,
  seconds: number | null,
) => void;

const GAP = 1000 / 40; // milliseconds between two frames

/** The colours of the page, as text a canvas understands. */
export function inks() {
  const style = getComputedStyle(document.documentElement);
  const of = (name: string) => style.getPropertyValue(name).trim() || '#888';
  return {
    hold: of('--hold-mark'),
    cave: of('--cave-mark'),
    grey: of('--ink-3'),
    ink: of('--ink'),
    surface: of('--surface'),
  };
}

/**
 * A picture that moves only while it can be seen and the visitor wants movement. It is decoration:
 * what it shows has to stand next to it in words. A new `mark` starts its clock again.
 */
export function Drawing(props: { draw: Draw; mark: string; className?: string }) {
  const { draw, mark, className } = props;
  const canvas = useRef<HTMLCanvasElement>(null);
  const latest = useRef(draw);
  const since = useRef(0);
  const again = useRef(() => {});
  useEffect(() => {
    latest.current = draw;
    again.current();
  }, [draw]);
  useEffect(() => {
    since.current = performance.now();
    again.current();
  }, [mark]);
  useEffect(() => {
    const element = canvas.current;
    const pen = element?.getContext('2d');
    if (!element || !pen) return;
    let frame = 0;
    let last = 0;
    let seen = true;
    const paint = (now: number | null) => {
      const scale = Math.min(devicePixelRatio || 1, 2);
      const [w, h] = [element.clientWidth, element.clientHeight];
      if (element.width !== Math.round(w * scale) || element.height !== Math.round(h * scale)) {
        element.width = Math.round(w * scale);
        element.height = Math.round(h * scale);
      }
      pen.setTransform(scale, 0, 0, scale, 0, 0);
      pen.clearRect(0, 0, w, h);
      latest.current(pen, w, h, now === null ? null : Math.max(0, now - since.current) / 1000);
    };
    const loop = (now: number) => {
      frame = requestAnimationFrame(loop);
      if (now - last < GAP) return;
      last = now;
      paint(now);
    };
    const run = () => {
      cancelAnimationFrame(frame);
      frame = 0;
      if (prefs().calm) paint(null);
      else if (seen && !document.hidden) frame = requestAnimationFrame(loop);
    };
    again.current = run;
    const unsubscribe = onPrefs(run);
    document.addEventListener('visibilitychange', run);
    const watch =
      'IntersectionObserver' in window
        ? new IntersectionObserver(([entry]) => {
            seen = entry?.isIntersecting ?? true;
            run();
          })
        : null;
    watch?.observe(element);
    const size = 'ResizeObserver' in window ? new ResizeObserver(run) : null;
    size?.observe(element);
    run();
    return () => {
      again.current = () => {};
      cancelAnimationFrame(frame);
      unsubscribe();
      document.removeEventListener('visibilitychange', run);
      watch?.disconnect();
      size?.disconnect();
    };
  }, []);
  return <canvas ref={canvas} aria-hidden="true" className={`block w-full ${className ?? ''}`} />;
}
