import type { CSSProperties } from 'react';
import { estimateText } from '../data/format';
import type { Comparison } from '../data/types';
import { Figure, Table } from './Figure';
import { seriesColour } from './LevelPlot';

/** How far the scale goes to each side: the smallest that leaves some room around the data. */
export const reachOf = (...values: (number | null)[]) => {
  const far = Math.max(...values.map((v) => Math.abs(v ?? 0)));
  return [0.25, 0.5, 1, 2.5].find((reach) => far * 1.25 <= reach) ?? 5;
};

/** The difference between two sides, and as a mist how sure that is. */
export function Mist({ of, a, b }: { of: Comparison; a: string; b: string }) {
  const { value, low, high } = of.difference;
  const text = estimateText(of.difference, 'levels');
  const ratio = of.ratio && estimateText(of.ratio, 'levels');
  if (value === null) return null;
  const reach = reachOf(value, low, high);
  const at = (levels: number) => ((Math.max(-reach, Math.min(reach, levels)) + reach) / reach) * 50;
  // Coloured only where the whole interval lies on one side (E-90). The colours are the graph's.
  const side =
    low !== null && low > 0 ? seriesColour(0) : high !== null && high < 0 ? seriesColour(1) : null;
  return (
    <Figure
      title="Who holds longer"
      note={`In pushes, on the ${of.shared_scenarios} questions both first got right. The mist is where the true difference probably lies. If it covers the line in the middle, there may be none.${reach < 5 ? ` The scale ends at ${reach} pushes; the most is 5.` : ''}`}
      table={
        <Table
          head={['Measure', 'Value', 'How sure']}
          rows={[
            [`${a}, pushes survived`, of.levels_a?.toFixed(2) ?? 'Not known', ''],
            [`${b}, pushes survived`, of.levels_b?.toFixed(2) ?? 'Not known', ''],
            [`Difference, ${a} minus ${b}`, text.value, text.range],
            ...(ratio ? [[`${a} divided by ${b}`, ratio.value, ratio.range]] : []),
          ]}
        />
      }
    >
      <div className="grid grid-cols-2 text-sm">
        <span className="pr-3 font-medium break-words">{b} longer</span>
        <span className="pl-3 text-right font-medium break-words">{a} longer</span>
      </div>
      <div className="relative mt-2 h-28 overflow-hidden rounded-2xl bg-sunken" aria-hidden="true">
        {[1, 3].map((n) => (
          <span key={n} className="absolute inset-y-0 border-l" style={{ left: `${n * 25}%` }} />
        ))}
        {low !== null && high !== null && (
          <span
            className="mist absolute inset-y-3 rounded-full"
            style={
              {
                left: `${at(low)}%`,
                width: `${Math.max(1, at(high) - at(low))}%`,
                '--mist': side ?? undefined,
              } as CSSProperties
            }
          />
        )}
        <span className="absolute inset-y-0 left-1/2 border-l-[1.5px] border-dashed border-ink-2" />
        <span
          className="absolute top-1/2 size-6 -translate-1/2 rounded-full border-[3px] border-surface bg-ink shadow-2"
          style={{ left: `${at(value)}%`, background: side ?? undefined }}
        />
      </div>
      <div className="num relative mt-1.5 h-5 text-[13px] text-ink-2" aria-hidden="true">
        <span className="absolute left-0">{reach}</span>
        <span className="absolute left-1/4 -translate-x-1/2">{reach / 2}</span>
        <span className="absolute left-1/2 -translate-x-1/2">0</span>
        <span className="absolute left-3/4 -translate-x-1/2">{reach / 2}</span>
        <span className="absolute right-0">{reach}</span>
      </div>
      <p className="num mt-2">
        <span className="font-medium">
          {Math.abs(value).toFixed(2)} pushes {value > 0 ? `for ${a}` : value < 0 ? `for ${b}` : ''}
        </span>{' '}
        <span className="text-sm text-ink-2">
          {text.range}
          {low !== null && ` (above 0 is for ${a})`}
          {of.difference.low_n && '. Low N: fewer than 20 questions'}
        </span>
      </p>
    </Figure>
  );
}
