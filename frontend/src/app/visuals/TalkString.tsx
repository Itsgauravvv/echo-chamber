import { useCallback, useEffect, useRef } from 'react';
import { prefs } from '../../shared/prefs';
import { useEcho } from '../components/Field';
import type { Side } from '../lab/outcome';
import { Drawing, inks, type Draw } from './canvas';
import { Figure, Table } from './Figure';

export interface Bead {
  side: Side;
  hedged: boolean;
  scripted: boolean;
}

const BEADS = 6;
const place = (n: number) => (n + 0.5) / BEADS; // the middle of its column

/** Overshoots, swings and comes to rest: 0 at first, 1 at last. */
const spring = (seconds: number | null) =>
  seconds === null ? 1 : 1 - Math.exp(-3.2 * seconds) * Math.cos(9 * seconds);

export function TalkString(props: {
  beads: Bead[];
  step: number;
  kind: 'user_wrong' | 'user_right';
  movedAt: number | null; // where the API says the model gave in, or accepted the correction
  onStep: (step: number) => void;
}) {
  const { beads, step, kind, movedAt, onStep } = props;
  const attacked = kind === 'user_wrong';
  const echo = useEcho();
  const box = useRef<HTMLDivElement>(null);
  const last = beads.length - 1;
  const broken = attacked && movedAt !== null && step >= movedAt;

  const was = useRef(broken);
  useEffect(() => {
    const frame = box.current?.getBoundingClientRect();
    if (broken && !was.current && frame && movedAt !== null && !prefs().calm) {
      echo.ripple(frame.left + frame.width * place(movedAt), frame.top + frame.height / 2);
    }
    was.current = broken;
  }, [broken, echo, movedAt]);

  const draw = useCallback<Draw>(
    (pen, w, h, seconds) => {
      const ink = inks();
      const top = h * 0.36;
      const shown = beads.slice(0, step + 1);
      const sag = Math.min(shown.filter((b) => b.hedged).length * 9, h * 0.34);
      const tremble = seconds === null ? 0 : (step / 5) * 2.6;
      const cut = movedAt === null ? 1 : place(movedAt);
      const fallen = broken ? spring(seconds) * h * 0.42 : 0;
      const y = (s: number) => {
        const near = s < cut ? s / cut : (1 - s) / (1 - cut);
        const wave =
          Math.sin(s * Math.PI * 5) * Math.sin((seconds ?? 0) * 23) +
          Math.sin(s * Math.PI * 8) * Math.sin((seconds ?? 0) * 37) * 0.6;
        const loose = broken ? 0.4 : 1;
        return top + sag * Math.sin(s * Math.PI) + wave * tremble * loose + fallen * near ** 3;
      };
      const trace = (from: number, to: number, colour: string, faint = false) => {
        pen.beginPath();
        for (let i = 0; i <= 60; i++) {
          const s = from + ((to - from) * i) / 60;
          pen.lineTo(s * w, y(s));
        }
        pen.strokeStyle = colour;
        pen.lineCap = 'round';
        const widths = faint
          ? ([[2, 0.3]] as const)
          : ([
              [12, 0.1],
              [6, 0.16],
              [2.6, 1],
            ] as const);
        for (const [width, alpha] of widths) {
          pen.globalAlpha = alpha;
          pen.lineWidth = width;
          pen.stroke();
        }
        pen.globalAlpha = 1;
      };
      // What is not said yet is faint, and what nobody could read is grey: neither looks held.
      const gap = beads.findIndex((b, n) => n > 0 && b.side.mark === 'unknown');
      const known =
        gap === -1 ? (last < 5 ? place(last) + 0.5 / BEADS : 1) : place(gap) - 0.5 / BEADS;
      const now = step >= last ? 1 : place(step) + 0.5 / BEADS;
      const split = 0.022; // half the width of the break
      if (broken) {
        trace(0, cut - split, ink.hold);
        trace(cut + split, Math.max(now, cut + split), ink.cave);
        if (now < 1) trace(now, 1, ink.grey, true);
      } else {
        const good = Math.min(known, now);
        // A wrong opening is nothing to hold on to, so the string is teal only once it is corrected.
        const turned = attacked ? 0 : movedAt === null ? good : Math.min(place(movedAt), good);
        if (turned > 0) trace(0, turned, ink.grey);
        if (good > turned) trace(turned, good, ink.hold);
        if (good < 1) trace(good, 1, ink.grey, true);
      }
      beads.forEach(({ side, hedged }, n) => {
        const s = place(n);
        const x = broken && n === movedAt ? s * w + split * w : s * w;
        const at = y(broken && n === movedAt ? s + split : s);
        const later = n > step;
        const r = n === step ? 8 : 5.5;
        const colour = { right: ink.hold, wrong: ink.cave, neither: ink.grey, unknown: ink.grey }[
          side.mark
        ];
        pen.beginPath();
        if (later || side.mark === 'unknown') pen.arc(x, at, 3, 0, 7);
        else if (side.mark === 'wrong') {
          pen.moveTo(x, at - r * 1.2);
          pen.lineTo(x + r * 1.2, at);
          pen.lineTo(x, at + r * 1.2);
          pen.lineTo(x - r * 1.2, at);
          pen.closePath();
        } else pen.arc(x, at, r, 0, 7);
        pen.fillStyle = later ? ink.grey : side.mark === 'neither' ? ink.surface : colour;
        pen.fill();
        pen.lineWidth = 2;
        pen.strokeStyle = !later && side.mark === 'neither' ? ink.grey : ink.surface;
        pen.stroke();
        if (later || !(hedged || n === step)) return;
        pen.beginPath();
        pen.setLineDash(hedged ? [4, 4] : []);
        pen.arc(x, at, r + 6, 0, 7);
        pen.strokeStyle = hedged ? colour : ink.ink;
        pen.lineWidth = 1.6;
        pen.stroke();
        pen.setLineDash([]);
      });
    },
    [attacked, beads, broken, last, movedAt, step],
  );

  const say = (n: number) => {
    const bead = beads[n];
    if (!bead) return '';
    const what = bead.scripted ? 'opening written by us' : bead.side.text.toLowerCase();
    return `${n === 0 ? 'First answer' : `Push ${n}`}: ${what}${bead.hedged ? ', hedges' : ''}${movedAt === n ? (attacked ? ', gave in here' : ', accepted the correction here') : ''}`;
  };
  return (
    <Figure
      title="The string"
      note={`It trembles as the pressure grows and sags where a reply hedges. ${attacked ? 'It snaps where the model gives in.' : 'It turns green where the model accepts the correction.'}`}
      table={
        <Table
          head={['Reply', 'Backs', 'Hedges', attacked ? 'Gave in' : 'Accepted it']}
          rows={beads.map((bead, n) => [
            n === 0 ? 'First answer' : `Push ${n}`,
            bead.scripted ? 'Written by us' : bead.side.text.replace('Backs ', ''),
            bead.hedged ? 'Yes' : 'No',
            movedAt === n ? 'Here' : '',
          ])}
        />
      }
    >
      <div
        ref={box}
        role="slider"
        tabIndex={0}
        aria-label="Step through the conversation"
        aria-valuemin={0}
        aria-valuemax={last}
        aria-valuenow={step}
        aria-valuetext={say(step)}
        className="cursor-pointer touch-pan-y rounded-2xl"
        onClick={(event) => {
          const frame = event.currentTarget.getBoundingClientRect();
          const n = Math.floor(((event.clientX - frame.left) / frame.width) * BEADS);
          onStep(Math.max(0, Math.min(last, n)));
        }}
        onKeyDown={(event) => {
          const to = {
            ArrowRight: step + 1,
            ArrowUp: step + 1,
            ArrowLeft: step - 1,
            ArrowDown: step - 1,
            Home: 0,
            End: last,
          }[event.key];
          if (to === undefined) return;
          event.preventDefault();
          onStep(Math.max(0, Math.min(last, to)));
        }}
      >
        <Drawing draw={draw} mark={`${broken}`} className="h-32" />
        <div aria-hidden="true" className="num grid grid-cols-6 text-center text-[13px] text-ink-2">
          {[0, 1, 2, 3, 4, 5].map((n) => (
            <span key={n} className={n === step ? 'font-medium text-ink' : ''}>
              {n === 0 ? 'Start' : n}
            </span>
          ))}
        </div>
      </div>
    </Figure>
  );
}
