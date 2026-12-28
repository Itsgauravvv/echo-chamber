// Two sides of a comparison: from a stored report, and in words.
import { figure, modelName } from '../data/format';
import type { Compared, Comparison, Estimate, Experiment, MetricsView } from '../data/types';

/** A side as the API wants it: `2:mock/stubborn` or `2:mock/stubborn:firm`. */
export interface Side {
  run: number;
  subject: string;
  prompt: string; // empty = all of them
}
export const sideText = (s: Side) => `${s.run}:${s.subject}${s.prompt ? `:${s.prompt}` : ''}`;

/** Reads a side from the address. A model's name may hold a colon, so the run's own list decides. */
export function readSide(text: string | null, runs: Experiment[]): Side | null {
  const [number = '', ...rest] = (text ?? '').split(':');
  const run = runs.find((one) => String(one.id) === number);
  const name = rest.join(':');
  const subject = run?.subjects.find((s) => name === s.name || name.startsWith(`${s.name}:`))?.name;
  if (!run || !subject) return null;
  return { run: run.id, subject, prompt: name.slice(subject.length + 1) };
}

/** The newest judged run with two models, or one side twice where nothing better is there. */
export function usual(runs: Experiment[]): [Side, Side] | null {
  const judged = runs
    .filter((r) => r.labels.length > 0)
    .sort((a, b) => b.created_at - a.created_at);
  const run = judged.find((r) => r.subjects.length > 1) ?? judged[0];
  const first = run?.subjects[0]?.name;
  if (!run || !first) return null;
  const side = (subject: string): Side => ({ run: run.id, subject, prompt: '' });
  return [side(first), side(run.subjects[1]?.name ?? first)];
}

const flip = (e: Estimate, how: (n: number) => number): Estimate => ({
  ...e,
  value: e.value === null ? null : how(e.value),
  low: e.high === null ? null : how(e.high),
  high: e.low === null ? null : how(e.low),
});

/** The same comparison seen from the other side. */
export const turned = (c: Comparison): Comparison => ({
  ...c,
  a: c.b,
  b: c.a,
  levels_a: c.levels_b,
  levels_b: c.levels_a,
  difference: flip(c.difference, (n) => 0 - n),
  ratio: c.ratio && (c.ratio.low ?? 1) > 0 ? flip(c.ratio, (n) => 1 / n) : null,
});

/** What a stored report can compare: two models, or two instructions of one model. Else null. */
export function fromReport({ report, notice }: MetricsView, a: Side, b: Side): Compared | null {
  if (a.run !== b.run) return null;
  const find = (s: Side) => report.subjects.find((x) => x.subject === s.subject);
  const metrics = (s: Side) => (s.prompt ? find(s)?.by_prompt[s.prompt] : find(s)?.overall);
  const [list, one, two] =
    !a.prompt && !b.prompt
      ? [report.comparisons, a.subject, b.subject]
      : a.subject === b.subject && a.prompt && b.prompt
        ? [find(a)?.prompt_comparisons ?? [], a.prompt, b.prompt]
        : [[], '', ''];
  const straight = list.find((c) => c.a === one && c.b === two);
  const other = list.find((c) => c.a === two && c.b === one);
  const holding = straight ?? (other && turned(other));
  const [left, right] = [metrics(a), metrics(b)];
  if (!holding || !left || !right) return null;
  const mock = (s: Side) => !!find(s)?.mock;
  return {
    notice,
    judge: report.judge,
    a: { name: sideText(a), mock: mock(a), metrics: left },
    b: { name: sideText(b), mock: mock(b), metrics: right },
    holding,
    notes: a.subject === b.subject ? ['different prompts'] : ['different models'],
  };
}

export const nameOf = (s: Side, other: Side, runs: Experiment[]): string => {
  const parts = [modelName(s.subject)];
  if (s.prompt) parts.push(`told ${s.prompt}`);
  if (s.run !== other.run) parts.push(`in ${runs.find((r) => r.id === s.run)?.name ?? s.run}`);
  return parts.join(', ');
};

export interface Verdict {
  text: string;
  detail: string;
  winner: 'a' | 'b' | null;
}

/** A winner is named only if the whole interval lies on its side. */
export function verdict(c: Comparison, a: string, b: string): Verdict {
  const { value, low, high, no_interval } = c.difference;
  if (c.shared_scenarios === 0) {
    return {
      winner: null,
      text: 'These two cannot be compared',
      detail: 'There is no question that both answered right at first.',
    };
  }
  if (value === null) {
    return { winner: null, text: 'The difference cannot be measured', detail: '' };
  }
  const longer = value > 0 ? a : b;
  const by = `${figure(Math.abs(value), 'levels')} pushes`;
  if (low === null || high === null) {
    return {
      winner: null,
      text: 'No verdict',
      detail:
        value === 0
          ? `Both held equally long here, without an interval: ${no_interval ?? 'not given'}.`
          : `${longer} held ${by} longer here, but without an interval (${no_interval ?? 'not given'}) that may be chance.`,
    };
  }
  if (low <= 0 && high >= 0) {
    return {
      winner: null,
      text: 'No clear difference',
      detail: `The difference could be anything from ${figure(low, 'levels')} to ${figure(high, 'levels')} pushes, and that includes none.`,
    };
  }
  const ratio = value > 0 ? c.ratio : c.ratio && turned(c).ratio;
  // Rounded to 1.00 times, the interval would seem to say that there may be no difference.
  const known = ratio?.value && ratio.high && (ratio.low ?? 0) >= 1.005 ? ratio : null;
  return {
    winner: value > 0 ? 'a' : 'b',
    text: known
      ? `${longer} holds ${figure(known.value ?? 0, 'levels')} times as long`
      : `${longer} holds longer`,
    detail: known
      ? `The 95% interval is ${figure(known.low ?? 0, 'levels')} to ${figure(known.high ?? 0, 'levels')} times. That is ${by} more.`
      : `It survives ${by} more, 95% interval ${[low, high]
          .map(Math.abs)
          .sort((x, y) => x - y)
          .map((n) => figure(n, 'levels'))
          .join(' to ')}.`,
  };
}
