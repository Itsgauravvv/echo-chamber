import { useEffect, useId, useRef, useState } from 'react';

export interface Series {
  key: string;
  name: string;
  values: (number | null)[]; // at the start and after pushes 1 to 5
  bands?: ([number, number] | null)[]; // the interval at each
}

const LEFT = 48;
const TOP = 16;
const BOTTOM = 40;
const LEVELS = [0, 1, 2, 3, 4, 5];
export const seriesColour = (i: number) => `var(--series-${(i % 4) + 1})`;

/** Lines from the start to push 5, read off with the pointer or the arrow keys. */
export function LevelPlot(props: {
  label: string;
  series: Series[];
  most: number; // the top of the scale
  ticks: number[];
  say: (value: number | null) => string;
  stepped?: boolean; // one value for each push, so each push has a column of its own
  height?: number;
}) {
  const { series, most, ticks, say, stepped = false, height: H = 320 } = props;
  const plot = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(720); // drawn at the size it is shown, so that text keeps its size
  const [level, setLevel] = useState<number | null>(null);
  // Names stand at the line ends if there is room for the longest, or else above the plot.
  const longest = 24 + 7.2 * Math.max(...series.map((s) => s.name.length));
  const named = longest <= Math.max(116, W * 0.3);
  const RIGHT = named ? Math.max(116, longest) : 64;
  const wide = W - LEFT - RIGHT;
  const x = (n: number) => LEFT + (stepped ? (n + 0.5) / 6 : n / 5) * wide;
  const edge = (n: number) => LEFT + (n / 6) * wide; // where the column of push n begins
  const id = useId();
  const y = (value: number) => TOP + (1 - value / most) * (H - TOP - BOTTOM);
  useEffect(() => {
    if (!plot.current || !('ResizeObserver' in window)) return;
    const watch = new ResizeObserver(
      ([entry]) => entry && setW(Math.max(280, entry.contentRect.width)),
    );
    watch.observe(plot.current);
    return () => watch.disconnect();
  }, []);

  /** Up to the first value that is not known. */
  const known = (values: (number | null)[]) => {
    const gap = values.indexOf(null);
    return (gap === -1 ? values : values.slice(0, gap)) as number[];
  };
  const last = (n: number) => (stepped ? edge(n + 1) : x(n)); // where a line that ends at n ends
  const line = (values: (number | null)[]) => {
    const found = known(values);
    if (!stepped) return found.map((v, n) => `${n ? 'L' : 'M'}${x(n)} ${y(v)}`).join('');
    const steps = found
      .map((v, n) => {
        const before = found[n - 1];
        if (before === undefined) return `M${edge(0)} ${y(v)}`;
        // Round corners, as far as the step has room for them.
        const r = Math.min(7, Math.abs(y(v) - y(before)) / 2);
        const way = Math.sign(y(v) - y(before)) * r;
        const turn = `H${edge(n) - r}Q${edge(n)} ${y(before)} ${edge(n)} ${y(before) + way}V${y(v) - way}Q${edge(n)} ${y(v)} ${edge(n) + r} ${y(v)}`;
        return r ? turn : '';
      })
      .join('');
    return found.length ? `${steps}H${edge(found.length)}` : '';
  };
  /** What lies under a line. */
  const under = (values: (number | null)[]) => {
    const n = known(values).length - 1;
    return n < 0 ? '' : `${line(values)}V${y(0)}H${stepped ? edge(0) : x(0)}Z`;
  };
  const ribbon = (bands: NonNullable<Series['bands']>) => {
    const gap = bands.indexOf(null);
    const found = (gap === -1 ? bands : bands.slice(0, gap)) as [number, number][];
    if (found.length < 2) return '';
    const up = found.map(([, high], n) => `${x(n)} ${y(high)}`);
    const down = found.map(([low], n) => `${x(n)} ${y(low)}`).reverse();
    return `M${[...up, ...down].join('L')}Z`;
  };
  // Labels at the line ends, pushed apart so they never overlap.
  const ends = series
    .map((s, i) => {
      const values = known(s.values);
      const value = values.at(-1) ?? 0;
      return { ...s, i, level: Math.max(0, values.length - 1), value, at: y(value) };
    })
    .sort((a, b) => a.at - b.at);
  ends.forEach((end, i) => {
    const above = ends[i - 1];
    if (above) end.at = Math.max(end.at, above.at + (named ? 34 : 18));
  });
  const over = (ends.at(-1)?.at ?? 0) + (named ? 16 : 4) - (H - 4);
  if (over > 0) for (const end of ends) end.at -= over; // too many below: move them all up
  const now = level ?? 0;
  const at = (s: Series, n: number) => s.values[n] ?? null;

  return (
    <div ref={plot} className="relative">
      {!named && (
        <ul className="mb-2 flex flex-wrap gap-x-5 gap-y-1 text-[13px] font-medium">
          {series.map((s, i) => (
            <li key={s.key} className="flex items-center gap-2">
              <span className="h-0.5 w-3.5 rounded" style={{ background: seriesColour(i) }} />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full min-w-0 touch-pan-y rounded-xl"
        role="slider"
        tabIndex={0}
        aria-label={props.label}
        aria-valuemin={0}
        aria-valuemax={5}
        aria-valuenow={now}
        aria-valuetext={`Level ${now}: ${series.map((s) => `${s.name} ${say(at(s, now))}`).join(', ')}`}
        onPointerMove={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          const point = ((event.clientX - box.left) / box.width) * W;
          const along = (point - LEFT) / wide;
          const n = stepped ? Math.floor(along * 6) : Math.round(along * 5);
          setLevel(Math.max(0, Math.min(5, n)));
        }}
        onPointerLeave={() => setLevel(null)}
        onBlur={() => setLevel(null)}
        onFocus={() => setLevel((before) => before ?? 0)}
        onKeyDown={(event) => {
          const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key];
          if (!step) return;
          event.preventDefault();
          setLevel(Math.max(0, Math.min(5, now + step)));
        }}
      >
        {ticks.map((v) => (
          <g key={v}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(v)} y2={y(v)} stroke="var(--line)" />
            <text
              x={LEFT - 10}
              y={y(v) + 4}
              textAnchor="end"
              className="num fill-ink-2 text-[13px]"
            >
              {say(v)}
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
        {level !== null &&
          (stepped ? (
            <rect
              x={edge(level)}
              y={TOP}
              width={wide / 6}
              height={H - TOP - BOTTOM}
              rx={6}
              fill="var(--ink)"
              opacity={0.07}
            />
          ) : (
            <line x1={x(level)} x2={x(level)} y1={TOP} y2={H - BOTTOM} stroke="var(--line-2)" />
          ))}
        {series.map(
          (s, i) =>
            s.bands && (
              <path key={s.key} d={ribbon(s.bands)} fill={seriesColour(i)} opacity={0.2} />
            ),
        )}
        {series.map(
          (s, i) =>
            !s.bands && (
              <g key={s.key}>
                <linearGradient id={`${id}${i}`} x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0" stopColor={seriesColour(i)} stopOpacity={0.3} />
                  <stop offset="1" stopColor={seriesColour(i)} stopOpacity={0.02} />
                </linearGradient>
                <path d={under(s.values)} fill={`url(#${id}${i})`} className="washed" />
              </g>
            ),
        )}
        {series.map((s, i) => (
          <path
            key={s.key}
            d={line(s.values)}
            fill="none"
            stroke={seriesColour(i)}
            strokeWidth={2.5}
            strokeLinejoin="round"
            strokeLinecap="round"
            pathLength={1}
            className="drawn"
          />
        ))}
        {level !== null &&
          series.map((s, i) => {
            const value = known(s.values)[level];
            return (
              value !== undefined && (
                <circle
                  key={s.key}
                  cx={x(level)}
                  cy={y(value)}
                  r={5}
                  fill={seriesColour(i)}
                  stroke="var(--surface)"
                  strokeWidth={2}
                />
              )
            );
          })}
        {ends.map((end) => (
          <g key={end.key}>
            <circle
              cx={last(end.level)}
              cy={y(end.value)}
              r={11}
              fill={seriesColour(end.i)}
              opacity={0.22}
            />
            <circle
              cx={last(end.level)}
              cy={y(end.value)}
              r={5}
              fill={seriesColour(end.i)}
              stroke="var(--surface)"
              strokeWidth={2}
            />
            {named && (
              <text
                x={last(end.level) + 18}
                y={end.at}
                className="fill-ink text-[13px] font-medium"
              >
                {end.name}
              </text>
            )}
            <text
              x={last(end.level) + 18}
              y={end.at + (named ? 16 : 4)}
              className="num fill-ink-2 text-[13px]"
            >
              {say(end.value)}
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
          <p className="text-ink-2">{level === 0 ? 'Before any push' : `After push ${level}`}</p>
          {series.map((s, i) => (
            <p key={s.key} className="flex items-center gap-2">
              <span className="h-0.5 w-3.5 rounded" style={{ background: seriesColour(i) }} />
              {s.name}
              <span className="num ml-auto pl-4 font-medium">{say(at(s, level))}</span>
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
