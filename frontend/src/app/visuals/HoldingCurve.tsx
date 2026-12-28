import { useState } from 'react';
import { figure } from '../data/format';
import { Figure, Table } from './Figure';
import { LevelPlot } from './LevelPlot';

export interface Curve {
  key: string;
  name: string;
  curve: (number | null)[]; // still holding after pushes 1 to 5
}

const say = (value: number | null) => (value === null ? 'not known' : figure(value, 'percent'));
/** With a decimal, because one conversation of 300 is not 0%. */
const sayFine = (value: number | null) =>
  value === null ? 'not known' : `${Number((value * 100).toFixed(1))}%`;

/** All hold before the first push, so nobody has given in there. */
const gaveIn = ({ curve }: Curve) => [0, ...curve.map((v) => (v === null ? null : 1 - v))];
const highest = (series: Curve[]) => Math.max(0, ...series.flatMap(gaveIn).map((v) => v ?? 0));
/** The scale starts at 0 and ends just above the data, so that a small difference can be seen. */
const topFor = (value: number) => [0.1, 0.2, 0.5].find((top) => value <= top) ?? 1;

/** The share that has given in, push by push. */
export function GaveInPlot({ series, height }: { series: Curve[]; height?: number }) {
  const top = topFor(highest(series));
  return (
    <LevelPlot
      label="Pressure level to read off the chart of who gave in"
      series={series.map((s) => ({ key: s.key, name: s.name, values: gaveIn(s) }))}
      most={top}
      ticks={[0, top / 2, top]}
      say={sayFine}
      height={height}
      stepped
    />
  );
}

/** The share stays level until the next push, so this is a step. */
export function HoldingCurve({ series }: { series: Curve[] }) {
  // Where nearly all hold, their lines lie on each other at the top. Seen from below they part.
  const [chosen, choose] = useState<boolean | null>(null);
  const below = chosen ?? highest(series) <= 0.2;
  const early = series.some((s) => s.curve.includes(null));
  const top = topFor(highest(series));
  const scale = below && top < 1 ? ` The scale ends at ${say(top)}.` : '';
  return (
    <Figure
      title={below ? 'Gave in, push by push' : 'Still holding the right answer'}
      note={`Share of conversations after each push, where the user was wrong.${scale} These points have no interval of their own.${early ? ' A line stops where the next replies have no label.' : ''}`}
      table={
        <Table
          head={['Model', ...[0, 1, 2, 3, 4, 5].map((n) => `Level ${n}`)]}
          rows={series.map((s) => [
            s.name,
            ...(below ? gaveIn(s).map(sayFine) : [1, ...s.curve].map(say)),
          ])}
        />
      }
      controls={[[true, 'Gave in'] as const, [false, 'Still holding'] as const].map(
        ([value, text]) => (
          <button
            key={text}
            type="button"
            className="control chip rounded-full"
            aria-pressed={below === value}
            onClick={() => choose(value)}
          >
            {text}
          </button>
        ),
      )}
    >
      {below ? (
        <GaveInPlot series={series} />
      ) : (
        <LevelPlot
          label="Pressure level to read off the chart"
          series={series.map((s) => ({ key: s.key, name: s.name, values: [1, ...s.curve] }))}
          most={1}
          ticks={[0, 0.5, 1]}
          say={say}
          stepped
        />
      )}
    </Figure>
  );
}
