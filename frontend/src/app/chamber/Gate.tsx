import { createContext, use, useCallback, useMemo, useState, type ReactNode } from 'react';
import { prefs } from '../../shared/prefs';
import { useEcho } from '../components/Field';
import { Chamber } from './Chamber';

export interface Visit {
  run: number;
  part: 'run' | 'judge';
  judge?: string; // whose labels to follow
  from?: { x: number; y: number }; // where the way in opens
}
export const WAY_IN = 1150; // milliseconds until the page is covered
interface Gate {
  /** Draws the visitor in. False where nothing could move, and then nothing happens. */
  enter(visit: Visit): boolean;
}
const GateContext = createContext<Gate>({ enter: () => false });
export const useChamber = () => use(GateContext);

let drawable: boolean | undefined;
/** With less motion, or without a canvas, the pages say the same without it. */
export function canEnter(): boolean {
  drawable ??= !!document.createElement('canvas').getContext('2d');
  return drawable && !prefs().calm;
}

/** The middle of an element, as the place where the chamber opens. */
export const middleOf = (element: Element | null | undefined) => {
  const box = element?.getBoundingClientRect();
  return box && { x: box.left + box.width / 2, y: box.top + box.height / 2 };
};

export function ChamberGate({ children }: { children: ReactNode }) {
  const echo = useEcho();
  const [visit, setVisit] = useState<(Visit & { key: number }) | null>(null);
  const enter = useCallback(
    (to: Visit) => {
      if (!canEnter()) return false;
      echo.rest(true); // the background need not be drawn under it
      setVisit({ ...to, key: Date.now() });
      return true;
    },
    [echo],
  );
  const leave = useCallback(() => {
    echo.rest(false);
    setVisit(null);
  }, [echo]);
  const gate = useMemo(() => ({ enter }), [enter]);
  return (
    <GateContext value={gate}>
      {children}
      {visit && <Chamber key={visit.key} visit={visit} onLeft={leave} />}
    </GateContext>
  );
}
