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
