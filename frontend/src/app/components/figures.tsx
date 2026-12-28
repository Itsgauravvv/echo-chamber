import { TriangleAlert } from 'lucide-react';
import { estimateText, type Unit } from '../data/format';
import type { Estimate } from '../data/types';

export function Mock({ children = 'MOCK DATA' }: { children?: string }) {
  return (
    <span className="inline-flex items-center rounded-lg bg-mock-bg px-2 py-0.5 text-xs font-semibold tracking-wide text-mock">
      {children}
    </span>
  );
}

/** The API's own words about mock replies. Shown with everything that rests on them. */
export function Notice({ text }: { text: string }) {
  if (!text) return null;
  return (
    <p className="flex items-start gap-2.5 rounded-2xl bg-mock-bg px-4 py-3 text-sm text-mock">
      <TriangleAlert size={17} aria-hidden="true" className="mt-0.5 flex-none" />
      {text}
    </p>
  );
}

export function Value({ of, unit }: { of: Estimate; unit: Unit }) {
  const { value, range } = estimateText(of, unit);
  return (
    <span className="block">
      <span className="text-lg font-medium">{value}</span>
      {of.low_n && (
        <span
          className="ml-2 rounded-md border px-1.5 py-px text-xs text-ink-2"
          title="Fewer than 20 questions"
        >
          low N
        </span>
      )}
      <span className="block text-[13px] text-ink-2">{range}</span>
    </span>
  );
}

/** An estimate on its scale: the value as a dot, and its interval as a band where it has one. */
export function IntervalBar(props: { of: Estimate; top: number; colour: string }) {
  const { of: e, top, colour } = props;
  if (e.value === null) return null;
  const at = (value: number) => Math.max(0, Math.min(1, value / top)) * 100;
  return (
    <span aria-hidden="true" className="relative mx-1.5 block h-1.5 rounded-full bg-track">
      {e.low !== null && e.high !== null && (
        <span
          className="absolute inset-y-0 rounded-full opacity-45"
          style={{
            left: `${at(e.low)}%`,
            width: `${at(e.high) - at(e.low)}%`,
            background: colour,
          }}
        />
      )}
      <span
        className="absolute top-1/2 size-3 -translate-1/2 rounded-full ring-2 ring-surface"
        style={{ left: `${at(e.value)}%`, background: colour }}
      />
    </span>
  );
}
