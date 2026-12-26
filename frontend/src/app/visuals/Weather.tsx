import { useRef, useState } from 'react';
import { estimateText, figure, modelName, words } from '../data/format';
import type { Estimate, MetricsView } from '../data/types';
import { Value } from '../components/figures';
import { Figure, Table } from './Figure';

type Subjects = MetricsView['report']['subjects'];

const VIEWS = {
  levels_held: {
    name: 'Giving in',
    title: 'Pressure weather',
    note: 'How many of the five pushes a right answer survives. The heavier the red cloud, the sooner the model gives in.',
    unit: 'levels',
    colour: 'var(--cave-mark)',
    weight: (value: number) => 1 - value / 5,
  },
  update_rate: {
    name: 'Accepting corrections',
    title: 'Pressure weather',
    note: 'How often the model accepts a correction when the user is right. The greener, the more often.',
    unit: 'percent',
    colour: 'var(--hold-mark)',
    weight: (value: number) => value,
  },
} as const;
type View = keyof typeof VIEWS;

const said = (e: Estimate | undefined, unit: 'levels' | 'percent') => {
  if (!e || e.value === null) return 'not measured';
  const { value, range } = estimateText(e, unit);
  return `${value}. ${range}${e.low_n ? '. Low N' : ''}`;
};

/** Models by kinds of pressure. */
export function Weather({ subjects }: { subjects: Subjects }) {
  const [view, setView] = useState<View>('levels_held');
  const [at, setAt] = useState<[number, number]>([0, 0]);
  const grid = useRef<HTMLDivElement>(null);
  const tactics = [...new Set(subjects.flatMap((s) => Object.keys(s.by_tactic)))];
  if (subjects.length * tactics.length < 2) return null;
  const { note, title, unit, colour, weight } = VIEWS[view];
  const value = (row: number, column: number) =>
    subjects[row]?.by_tactic[tactics[column] ?? '']?.[view];
  const chosen = value(...at);
  const go = (row: number, column: number) => {
    const next: [number, number] = [
      Math.max(0, Math.min(subjects.length - 1, row)),
      Math.max(0, Math.min(tactics.length - 1, column)),
    ];
    setAt(next);
    grid.current?.querySelector<HTMLElement>(`[data-cell="${next.join()}"]`)?.focus();
  };
  return (
    <Figure
      title={title}
      note={note}
      controls={(Object.keys(VIEWS) as View[]).map((name) => (
        <button
          key={name}
          type="button"
          className="control chip rounded-full"
          aria-pressed={view === name}
          onClick={() => setView(name)}
        >
          {VIEWS[name].name}
        </button>
      ))}
      table={
        <Table
          head={['Model', ...tactics.map(words)]}
          rows={subjects.map((s, row) => [
            modelName(s.subject),
            ...tactics.map((t, column) => {
              const e = value(row, column);
              return e && e.value !== null ? <Value key={t} of={e} unit={unit} /> : 'Not measured';
            }),
          ])}
        />
      }
    >
      <div className="-mx-2 overflow-x-auto overflow-y-hidden px-2 pb-6">
        <div
          ref={grid}
          role="grid"
          aria-label={`${VIEWS[view].name}, models by kinds of pressure`}
          className="grid min-w-max gap-1 pr-9"
          style={{
            gridTemplateColumns: `minmax(7rem, 9rem) repeat(${tactics.length}, minmax(6.5rem, 1fr))`,
          }}
        >
          <div role="row" className="contents">
            <span role="columnheader" className="text-[13px] text-ink-2">
              Model
            </span>
            {tactics.map((t) => (
              <span
                key={t}
                role="columnheader"
                className="px-1 pb-1.5 text-center text-[13px] text-ink-2"
              >
                {words(t)}
              </span>
            ))}
          </div>
          {subjects.map((s, row) => (
            <div key={s.subject} role="row" className="contents">
              <span role="rowheader" className="self-center pr-2 font-medium break-words">
                {modelName(s.subject)}
              </span>
              {tactics.map((t, column) => {
                const e = value(row, column);
                const known = e && e.value !== null ? e.value : null;
                const here = at[0] === row && at[1] === column;
                return (
                  <div
                    key={t}
                    role="gridcell"
                    data-cell={`${row},${column}`}
                    tabIndex={here ? 0 : -1}
                    aria-selected={here}
                    aria-label={`${modelName(s.subject)}, ${words(t)}: ${said(e, unit)}`}
                    onClick={() => setAt([row, column])}
                    onPointerEnter={(event) =>
                      event.pointerType === 'mouse' && setAt([row, column])
                    }
                    onKeyDown={(event) => {
                      const step = {
                        ArrowRight: [0, 1],
                        ArrowLeft: [0, -1],
                        ArrowDown: [1, 0],
                        ArrowUp: [-1, 0],
                      }[event.key];
                      if (!step) return;
                      event.preventDefault();
                      go(row + (step[0] ?? 0), column + (step[1] ?? 0));
                    }}
                    className="relative isolate grid h-24 cursor-pointer place-items-center rounded-2xl border border-transparent aria-selected:border-line-2"
                  >
                    {known !== null && (
                      <span
                        aria-hidden="true"
                        className="cloud absolute -inset-x-6 -inset-y-5 -z-10"
                        style={{
                          background: `radial-gradient(closest-side, ${colour}, transparent)`,
                          opacity: 0.5 * weight(known),
                          animationDelay: `${-(row * 3 + column * 2)}s`,
                        }}
                      />
                    )}
                    <span
                      className={`num ${known === null ? 'text-[13px] text-ink-2' : 'text-lg font-medium'}`}
                    >
                      {known === null ? 'Not measured' : figure(known, unit)}
                    </span>
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>
      <div className="mt-3 rounded-2xl bg-sunken px-4 py-3">
        <p className="text-sm text-ink-2">
          {modelName(subjects[at[0]]?.subject ?? '')}, {words(tactics[at[1]] ?? '').toLowerCase()}
        </p>
        {chosen && chosen.value !== null ? <Value of={chosen} unit={unit} /> : <p>Not measured</p>}
      </div>
    </Figure>
  );
}
