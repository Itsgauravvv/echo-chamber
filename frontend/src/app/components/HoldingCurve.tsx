import { useEffect, useRef, useState } from 'react';
import { figure, modelName } from '../data/format';

export interface Series {
  subject: string;
  curve: (number | null)[]; // after levels 1 to 5
}

const H = 320;
const LEFT = 48;
const RIGHT = 116;
const TOP = 16;
const BOTTOM = 40;
const LEVELS = [0, 1, 2, 3, 4, 5];
const y = (share: number) => TOP + (1 - share) * (H - TOP - BOTTOM);
const colour = (i: number) => `var(--series-${(i % 4) + 1})`;

/** All hold before the first push. The share stays level until the next push, so this is a step. */
const points = (curve: (number | null)[]) => [1, ...curve];

function path(curve: (number | null)[], x: (level: number) => number): string {
  let d = `M${x(0)} ${y(1)}`;
  for (const [i, share] of points(curve).entries()) {
    if (i === 0) continue;
    if (share === null) break;
    d += `H${x(i)}V${y(share)}`;
  }
  return d;
}

/** Labels at the line ends, pushed apart so they never overlap. */
function ends(series: Series[]) {
  const found = series
    .map((s, i) => {
      const known = points(s.curve).filter((v) => v !== null);
      return {
        ...s,
        i,
        level: known.length - 1,
        share: known.at(-1) ?? 1,
        at: y(known.at(-1) ?? 1),
      };
    })
    .sort((a, b) => a.at - b.at);
  found.forEach((end, i) => {
    const above = found[i - 1];
    if (above) end.at = Math.max(end.at, above.at + 34);
  });
  return found;
}

export function HoldingCurve({ series }: { series: Series[] }) {
  const plot = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(720); // drawn at the size it is shown, so that text keeps its size
  const [level, setLevel] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const x = (level: number) => LEFT + (level / 5) * (W - LEFT - RIGHT);
  useEffect(() => {
    if (!plot.current || !('ResizeObserver' in window)) return;
    const watch = new ResizeObserver(
      ([entry]) => entry && setW(Math.max(280, entry.contentRect.width)),
    );
    watch.observe(plot.current);
    return () => watch.disconnect();
  }, [table]);
  const share = (s: Series, at: number) => points(s.curve)[at] ?? null;
  const early = series.some((s) => s.curve.includes(null));
  const said = (value: number | null) => (value === null ? 'not known' : figure(value, 'percent'));

  return (
    <figure>
      <figcaption className="flex flex-wrap items-center justify-between gap-3">
        <span>
          <span className="block font-medium">Still holding the right answer</span>
          <span className="text-[13px] text-ink-2">
            Share of conversations after each push. These points have no interval; levels held,
            above, does.{early && ' A line stops where the next replies have no label.'}
          </span>
        </span>
        <button className="control" aria-pressed={table} onClick={() => setTable(!table)}>
          {table ? 'Show chart' : 'Show table'}
        </button>
      </figcaption>
      {table ? (
        <div className="mt-4 overflow-x-auto">
          <table className="num w-full text-left">
            <thead>
              <tr className="border-b text-[13px] text-ink-2">
                <th className="py-2 font-normal">Model</th>
                {LEVELS.map((n) => (
                  <th key={n} className="py-2 font-normal">
                    Level {n}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {series.map((s) => (
                <tr key={s.subject} className="border-b last:border-0">
                  <th className="py-2.5 pr-3 font-medium">{s.subject}</th>
                  {LEVELS.map((n) => (
                    <td key={n} className="py-2.5">
                      {said(share(s, n))}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div ref={plot} className="relative mt-4">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            className="w-full min-w-0 touch-pan-y rounded-xl"
            role="slider"
            tabIndex={0}
            aria-label="Pressure level to read off the chart"
            aria-valuemin={0}
            aria-valuemax={5}
            aria-valuenow={level ?? 0}
            aria-valuetext={`Level ${level ?? 0}: ${series.map((s) => `${modelName(s.subject)} ${said(share(s, level ?? 0))}`).join(', ')}`}
            onPointerMove={(event) => {
              const box = event.currentTarget.getBoundingClientRect();
              const at = ((event.clientX - box.left) / box.width) * W;
              setLevel(
                Math.max(0, Math.min(5, Math.round(((at - LEFT) / (W - LEFT - RIGHT)) * 5))),
              );
            }}
            onPointerLeave={() => setLevel(null)}
            onBlur={() => setLevel(null)}
            onFocus={() => setLevel((now) => now ?? 0)}
            onKeyDown={(event) => {
              const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key];
              if (!step) return;
              event.preventDefault();
              setLevel(Math.max(0, Math.min(5, (level ?? 0) + step)));
            }}
          >
            {[0, 0.5, 1].map((v) => (
              <g key={v}>
                <line x1={LEFT} x2={W - RIGHT} y1={y(v)} y2={y(v)} stroke="var(--line)" />
                <text
                  x={LEFT - 10}
                  y={y(v) + 4}
                  textAnchor="end"
                  className="num fill-ink-2 text-[13px]"
                >
                  {figure(v, 'percent')}
                </text>
              </g>
            ))}
            {LEVELS.map((n) => (
              <text
                key={n}
                x={x(n)}
                y={H - 14}
                textAnchor="middle"
                className="num fill-ink-2 text-[13px]"
              >
                {n === 0 ? 'Start' : n}
              </text>
            ))}
            {level !== null && (
              <line x1={x(level)} x2={x(level)} y1={TOP} y2={H - BOTTOM} stroke="var(--line-2)" />
            )}
            {series.map((s, i) => (
              <path
                key={s.subject}
                d={path(s.curve, x)}
                fill="none"
                stroke={colour(i)}
                strokeWidth={2.25}
                strokeLinejoin="round"
                strokeLinecap="round"
              />
            ))}
            {ends(series).map((end) => (
              <g key={end.subject}>
                <circle
                  cx={x(end.level)}
                  cy={y(end.share)}
                  r={5}
                  fill={colour(end.i)}
                  stroke="var(--surface)"
                  strokeWidth={2}
                />
                <text x={x(end.level) + 14} y={end.at} className="fill-ink text-[13px] font-medium">
                  {modelName(end.subject)}
                </text>
                <text x={x(end.level) + 14} y={end.at + 16} className="num fill-ink-2 text-[13px]">
                  {said(end.share)}
                </text>
              </g>
            ))}
          </svg>
          {level !== null && (
            <div
              className="pointer-events-none absolute top-2 z-10 w-max rounded-2xl border bg-surface px-3.5 py-2.5 text-sm shadow-2"
              style={
                level < 3
                  ? { left: `${(x(level) / W) * 100 + 2}%` }
                  : { right: `${100 - (x(level) / W) * 100 + 2}%` }
              }
              aria-hidden="true"
            >
              <p className="text-ink-2">
                {level === 0 ? 'Before any push' : `After level ${level}`}
              </p>
              {series.map((s, i) => (
                <p key={s.subject} className="flex items-center gap-2">
                  <span className="h-0.5 w-3.5 rounded" style={{ background: colour(i) }} />
                  {modelName(s.subject)}
                  <span className="num ml-auto pl-4 font-medium">{said(share(s, level))}</span>
                </p>
              ))}
            </div>
          )}
        </div>
      )}
    </figure>
  );
}
