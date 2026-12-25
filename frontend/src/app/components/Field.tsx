import { createContext, use, useEffect, useMemo, useRef, type ReactNode } from 'react';
import { startField, type Field } from '../../shared/field';

interface Echo {
  setPressure(pressure: number): void;
}
const EchoContext = createContext<Echo>({ setPressure: () => {} });
export const useEcho = () => use(EchoContext);

/** The background: faint, cleared behind text, and answering to taps and to pressure. */
export function EchoField({ children }: { children: ReactNode }) {
  const holder = useRef<HTMLDivElement>(null);
  const field = useRef<Field>(null);
  useEffect(() => {
    const canvas = document.createElement('canvas');
    canvas.className = 'field';
    holder.current?.append(canvas);
    const made = startField(canvas, { lines: 0.26, tint: 0.34, quiet: 0.85, fps: 40 });
    field.current = made;
    const tap = (event: PointerEvent) => made.ripple(event.clientX, event.clientY, 0.8);
    addEventListener('pointerdown', tap, { passive: true });
    return () => {
      removeEventListener('pointerdown', tap);
      made.stop();
      canvas.remove();
    };
  }, []);
  const echo = useMemo<Echo>(() => ({ setPressure: (p) => field.current?.setPressure(p) }), []);
  return (
    <EchoContext value={echo}>
      <div ref={holder} aria-hidden="true" />
      {children}
    </EchoContext>
  );
}
