import { createContext, use, useEffect, useMemo, useRef, type ReactNode } from 'react';
import { startField, type Field } from '../../shared/field';
import type { Act } from '../live/replay';
import { startStage, type Stage } from '../live/stage';

interface Echo {
  setPressure(pressure: number): void;
  act(act: Act): void; // something happened in a conversation
  clear(): void; // no conversations any more
  ripple(x: number, y: number): void; // an echo from a point in the window
  rest(resting: boolean): void; // something covers all of it
}
const nothing = () => {};
const EchoContext = createContext<Echo>({
  setPressure: nothing,
  act: nothing,
  clear: nothing,
  ripple: nothing,
  rest: nothing,
});
export const useEcho = () => use(EchoContext);

/** The background: faint, cleared behind text, and answering to taps, pressure and conversations. */
export function EchoField({ children }: { children: ReactNode }) {
  const holder = useRef<HTMLDivElement>(null);
  const field = useRef<Field>(null);
  const stage = useRef<Stage>(null);
  const resting = useRef(false);
  useEffect(() => {
    const canvas = document.createElement('canvas');
    canvas.className = 'field';
    const over = document.createElement('canvas');
    over.className = 'stage';
    holder.current?.append(canvas, over);
    const made = startField(canvas, { lines: 0.26, tint: 0.34, quiet: 0.85, fps: 40 });
    const actors = startStage(over, (x, y) => made.ripple(x, y, 1));
    field.current = made;
    stage.current = actors;
    const tap = (event: PointerEvent) => made.ripple(event.clientX, event.clientY, 0.8);
    addEventListener('pointerdown', tap, { passive: true });
    return () => {
      removeEventListener('pointerdown', tap);
      actors.stop();
      made.stop();
      canvas.remove();
      over.remove();
    };
  }, []);
  const echo = useMemo<Echo>(
    () => ({
      setPressure: (p) => field.current?.setPressure(p),
      act: (act) => void (resting.current || stage.current?.act(act)),
      clear: () => stage.current?.clear(),
      ripple: (x, y) => field.current?.ripple(x, y, 2),
      rest(value) {
        resting.current = value;
        if (value) stage.current?.clear();
        field.current?.rest(value);
      },
    }),
    [],
  );
  return (
    <EchoContext value={echo}>
      <div ref={holder} aria-hidden="true" />
      {children}
    </EchoContext>
  );
}
