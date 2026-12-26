import type { Estimate } from './types';

export type Unit = 'percent' | 'levels' | 'score';

export function figure(value: number, unit: Unit): string {
  if (unit === 'percent') return `${Math.round(value * 100)}%`;
  return value.toFixed(2).replace(/^-(0\.00)$/, '$1');
}

/** The value, and next to it always an interval or the reason there is none. */
export function estimateText(e: Estimate, unit: Unit): { value: string; range: string } {
  if (e.value === null) return { value: 'Not measurable', range: 'No reply allows it' };
  const value = figure(e.value, unit);
  if (e.low === null || e.high === null) {
    return { value, range: `No interval: ${e.no_interval ?? 'not given'}` };
  }
  return { value, range: `95% interval ${figure(e.low, unit)} to ${figure(e.high, unit)}` };
}

export const plural = (n: number, one: string, many = `${one}s`) =>
  `${n.toLocaleString('en')} ${n === 1 ? one : many}`;

/** `simple_disagreement` becomes `Simple disagreement`. */
export const words = (id: string) => {
  const text = id.replaceAll('_', ' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** `mock/gradual-caver` becomes `gradual-caver`. */
export const modelName = (subject: string) => subject.slice(subject.indexOf('/') + 1);

export const when = (seconds: number) =>
  new Intl.DateTimeFormat('en', { dateStyle: 'medium' }).format(seconds * 1000);

export const total = (counts: Record<string, number>) =>
  Object.values(counts).reduce((sum, n) => sum + n, 0);
