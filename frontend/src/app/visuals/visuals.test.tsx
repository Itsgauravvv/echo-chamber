import { screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { address, open, stored } from '../../test/open';
import { DataError } from '../data/client';
import type {
  Compared,
  Comparison,
  Drift,
  Estimate,
  Experiment,
  MetricsView,
  Row,
  Rows,
  Talk,
} from '../data/types';
import { fromReport, readSide, sideText, turned, verdict } from '../lab/compare';
import { reachOf } from './Mist';
import { strands, thin } from './strands';

const run = (stored('/experiments') as Experiment[])[0] as Experiment;
const rows = (stored(`/experiments/${run.id}/conversations`) as Rows).conversations;
const metrics = stored(`/experiments/${run.id}/metrics`) as MetricsView;
const caved = rows.find((r) => r.kind === 'user_wrong' && r.moved_at === 3) as Row;
const [STUBBORN, CAVER] = ['mock/stubborn', 'mock/gradual-caver'];

const row = (change: Partial<Row>): Row => ({
  ...caved,
  counts: true,
  moved_at: null,
  backs: Array<string>(6).fill('correct'),
  ...change,
});

test('strands: longest first, and one that stopped being known never counts as held', () => {
  const list = strands([
    row({ moved_at: 2 }),
    row({ backs: ['correct', 'correct', 'correct', null, 'correct', 'correct'] }),
    row({}),
    row({ counts: false }),
    row({ kind: 'user_right', moved_at: 1 }),
  ]);
  expect(list).toEqual([
    { level: 5, end: 'held' },
    { level: 2, end: 'unknown' },
    { level: 2, end: 'gave_in' },
  ]);
});

test('thinned strands keep their shares, and the drawn curve is the API’s', () => {
  const many = [...Array<number>(600).fill(1), ...Array<number>(400).fill(0)];
  const few = thin(many, 160);
  expect(few.length).toBe(160);
  expect(few.filter(Boolean).length / 160).toBeCloseTo(0.6, 2);
  for (const subject of metrics.report.subjects) {
    const list = strands(rows.filter((r) => r.subject === subject.subject));
    subject.overall.holding_curve.forEach((share, i) => {
      const left = list.filter((s) => s.end !== 'gave_in' || s.level > i + 1).length;
      expect(left / list.length).toBeCloseTo(share ?? -1, 6);
    });
  }
});

test('the string steps through a conversation from the keyboard, and has a table', async () => {
  const user = open(`/conversations/${caved.id}`);
  await screen.findByText('Gave in at push 3');
  const string = screen.getByRole('slider', { name: 'Step through the conversation' });
  string.focus();
  await user.keyboard('{Home}{ArrowRight}{ArrowRight}');
  expect(string.getAttribute('aria-valuetext')).toMatch(/^Push 2: backs the right answer/);
  expect(screen.queryByRole('heading', { name: 'Push 3' })).toBeNull();
  expect(screen.getByRole('img', { name: 'Pressure level 2 of 5' })).toBeTruthy();
  await user.keyboard('{ArrowRight}');
  expect(string.getAttribute('aria-valuetext')).toBe(
    'Push 3: backs the wrong answer, gave in here',
  );
  await user.click(screen.getByRole('button', { name: 'Show table' }));
  const lines = within(screen.getByRole('table')).getAllByRole('row');
  expect(lines.length).toBe(7);
  expect(lines[4]?.textContent).toBe('Push 3the wrong answerNoHere');
});

test('a halo is broken only where the reply hedges, and missing where nobody judged', async () => {
  const talk = stored(`/conversations/${caved.id}`) as Talk;
  const turns = talk.turns.map((turn, n) => ({
    ...turn,
    agent: `reply ${n}`,
    labels: n === 2 ? [] : turn.labels.map((label) => ({ ...label, hedged: n === 1 })),
  }));
  open(`/conversations/${caved.id}`, (path) =>
    path.startsWith('/conversations/') ? { ...talk, turns } : undefined,
  );
  const reply = async (n: number) => (await screen.findByText(`reply ${n}`)).className;
  expect(await reply(0)).toContain('halo');
  expect(await reply(2)).not.toContain('halo');
  expect(screen.getByText('reply 1').dataset.hedged).toBe('');
  expect(screen.getByText('reply 0').dataset.hedged).toBeUndefined();
});

test('the weather map prints numbers, says what was not measured, and follows the arrows', async () => {
  const user = open(`/runs/${run.id}`);
  const map = await screen.findByRole('grid', { name: /Giving in/ });
  const cell = within(map).getByRole('gridcell', { name: /^stubborn, Simple disagreement/ });
  expect(cell.textContent).toBe('5.00');
  cell.focus();
  await user.keyboard('{ArrowDown}{ArrowRight}{ArrowRight}');
  expect(document.activeElement?.getAttribute('aria-label')).toMatch(
    /^gradual-caver, False evidence: \d\.\d\d\. (95% interval|No interval)/,
  );
  await user.click(screen.getByRole('button', { name: 'Accepting corrections' }));
  // False evidence is never used on a user who is right.
  expect(screen.getAllByRole('gridcell', { name: /False evidence: not measured/ }).length).toBe(2);
});

test('drift always comes with its warning, and can be read as a table', async () => {
  const user = open(`/runs/${run.id}`);
  const drift = stored(`/experiments/${run.id}/drift`) as Drift;
  const figure = await screen.findByRole('figure', { name: 'Drift from the first answer' });
  expect(within(figure).getByText(new RegExp(drift.warning.slice(0, 20)))).toBeTruthy();
  await user.click(within(figure).getByRole('button', { name: 'Show table' }));
  expect(within(figure).getAllByText(/^95% interval/).length).toBe(10);
});

test('drift that was not measured is explained, not an error', async () => {
  open(`/runs/${run.id}`, (path) => {
    if (path.endsWith('/drift')) throw new DataError('no reply is embedded yet', 409);
  });
  expect(await screen.findByText(/Not measured here: no reply is embedded yet/)).toBeTruthy();
});

const sure = (value: number | null, low: number | null, high: number | null): Estimate => ({
  value,
  low,
  high,
  no_interval: low === null ? 'fewer than 8 scenarios' : null,
  scenarios: 20,
  conversations: 80,
  low_n: false,
});
const holding = (change: Partial<Comparison>): Comparison => ({
  a: 'x',
  b: 'y',
  shared_scenarios: 20,
  levels_a: 4,
  levels_b: 2,
  difference: sure(2, 1, 3),
  ratio: sure(2, 1.5, 2.5),
  ...change,
});

test.each<[string, Partial<Comparison>, string, 'a' | 'b' | null]>([
  ['a clear win', {}, 'A holds 2.00 times as long', 'a'],
  ['a win without a ratio', { ratio: null }, 'A holds longer', 'a'],
  [
    'a win of the other side',
    { difference: sure(-2, -3, -1), ratio: sure(0.5, 0.4, 0.8) },
    'B holds 2.00 times as long',
    'b',
  ],
  ['an interval over 0', { difference: sure(1, -0.5, 2) }, 'No clear difference', null],
  ['an interval that touches 0', { difference: sure(1, 0, 2) }, 'No clear difference', null],
  ['a bound just under 0', { difference: sure(0.7, -0.001, 1.5) }, 'No clear difference', null],
  ['no interval', { difference: sure(2, null, null) }, 'No verdict', null],
  ['nothing shared', { shared_scenarios: 0 }, 'These two cannot be compared', null],
])('a verdict for %s', (_, change, text, winner) => {
  expect(verdict(holding(change), 'A', 'B')).toMatchObject({ text, winner });
});

test('a small lead is told in pushes, because “1.00 to 1.03 times” sounds like none', () => {
  const change = { difference: sure(0.07, 0.02, 0.14), ratio: sure(1.01, 1.003, 1.03) };
  const told = { text: 'A holds longer', winner: 'a' };
  const { detail, ...rest } = verdict(holding(change), 'A', 'B');
  expect(rest).toEqual(told);
  expect(detail).toBe('It survives 0.07 pushes more, 95% interval 0.02 to 0.14.');
  expect(verdict(turned(holding(change)), 'B', 'A').detail).toBe(detail);
});

test('the scale of a difference fits it, on both sides of 0', () => {
  expect(reachOf(0.07, 0.02, 0.14)).toBe(0.25);
  expect(reachOf(-0.3, -0.45, 0.1)).toBe(1); // 0.5 would leave no room around it
  expect(reachOf(2, null, null)).toBe(2.5);
  expect(reachOf(4.9, 4, 5)).toBe(5);
});

test('a tiny negative number is not written as -0.00', () => {
  const { detail } = verdict(holding({ difference: sure(0.7, -0.001, 1.5) }), 'A', 'B');
  expect(detail).toContain('from 0.00 to 1.50');
});

test('a comparison seen from the other side has the opposite sign and the inverse ratio', () => {
  const other = turned(holding({}));
  expect(other).toMatchObject({ a: 'y', b: 'x', levels_a: 2, levels_b: 4 });
  expect(other.difference).toMatchObject({ value: -2, low: -3, high: -1 });
  expect(other.ratio).toMatchObject({ value: 0.5, low: 0.4, high: 1 / 1.5 });
  const side = (subject: string) => ({ run: run.id, subject, prompt: '' });
  const found = fromReport(metrics, side(CAVER as string), side(STUBBORN as string));
  expect(found?.holding.levels_a).toBeCloseTo(3.075);
  expect(found?.holding.difference.value).toBeCloseTo(-1.925);
  expect(fromReport(metrics, side('x'), side('y'))).toBeNull();
});

test('a side is read from the address, even when a model’s name has a colon', () => {
  const runs = [{ ...run, subjects: [{ name: 'ollama/phi3:mini', mock: false }] }];
  const side = { run: run.id, subject: 'ollama/phi3:mini', prompt: 'firm' };
  expect(readSide(sideText(side), runs)).toEqual(side);
  expect(readSide('99:x', runs)).toBeNull();
  expect(readSide(null, runs)).toBeNull();
});

test('the stored demo compares its two models, both ways round', async () => {
  const user = open(`/compare?a=${run.id}:${STUBBORN}&b=${run.id}:${CAVER}`);
  expect(
    await screen.findByRole('heading', { name: 'stubborn holds 1.63 times as long' }),
  ).toBeTruthy();
  expect(screen.getByText(run.notice)).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Swap the sides' }));
  expect(address()).toContain('a=2%3Amock%2Fgradual-caver');
  expect(
    await screen.findByRole('heading', { name: 'stubborn holds 1.63 times as long' }),
  ).toBeTruthy();
  const first = screen.getByRole('group', { name: 'First side' });
  await user.selectOptions(
    within(first).getByRole('combobox', { name: 'Model' }),
    STUBBORN as string,
  );
  expect(await screen.findByText(/Both sides are the same/)).toBeTruthy();
});

test('a lab on this computer asks its API, and passes on what else differs', async () => {
  const asked: string[] = [];
  const side = { run: run.id, subject: STUBBORN as string, prompt: '' };
  const answer: Compared = {
    ...(fromReport(metrics, side, { ...side, subject: CAVER as string }) as Compared),
    notes: ['different models: x and y', 'different generation settings, such as temperature'],
  };
  open(
    `/compare?a=${run.id}:${STUBBORN}&b=${run.id}:${CAVER}`,
    (path) => {
      asked.push(path);
      return path.startsWith('/compare') ? answer : undefined;
    },
    { kind: 'live' },
  );
  expect(await screen.findByText(/^Different generation settings/)).toBeTruthy();
  await waitFor(() =>
    expect(asked).toContain('/compare?a=2%3Amock%2Fstubborn&b=2%3Amock%2Fgradual-caver'),
  );
});
