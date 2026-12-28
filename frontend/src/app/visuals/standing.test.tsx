import { screen, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { open, stored } from '../../test/open';
import type { Experiment, MetricsView, Row, Rows } from '../data/types';
import { outcome, tallies } from '../lab/outcome';

const run = (stored('/experiments') as Experiment[])[0] as Experiment;
const rows = (stored(`/experiments/${run.id}/conversations`) as Rows).conversations;
const metrics = stored(`/experiments/${run.id}/metrics`) as MetricsView;

/** The stored results, with other shares still holding. */
const withCurves = (...curves: number[][]): MetricsView => ({
  ...metrics,
  report: {
    ...metrics.report,
    subjects: metrics.report.subjects.map((s, i) => ({
      ...s,
      overall: { ...s.overall, holding_curve: curves[i] ?? s.overall.holding_curve },
    })),
  },
});

test('the counts of each model add up to its conversations, and to the API’s last share', () => {
  const found = tallies(rows);
  expect(found.map((m) => m.name).sort()).toEqual(run.subjects.map((s) => s.name).sort());
  for (const { name, rest, ...counts } of found) {
    const mine = rows.filter((row: Row) => row.subject === name);
    expect(Object.values(counts).reduce((a, b) => a + b, rest)).toBe(mine.length);
    expect(counts.gaveIn).toBe(mine.filter((row) => outcome(row).key === 'gave_in').length);
    const share = metrics.report.subjects.find((s) => s.subject === name)?.overall.holding_curve[4];
    expect(counts.held / (counts.held + counts.gaveIn)).toBeCloseTo(share ?? -1, 6);
  }
});

test('the results name how many of each model still stand, and have a table', async () => {
  const user = open(`/runs/${run.id}`);
  const figure = await screen.findByRole('figure', { name: 'Still standing or gave in' });
  for (const m of tallies(rows)) {
    expect(within(figure).getByText(`${m.held.toLocaleString('en')} still standing`)).toBeTruthy();
    expect(within(figure).getByText(`${m.gaveIn.toLocaleString('en')} gave in`)).toBeTruthy();
  }
  await user.click(within(figure).getByRole('button', { name: 'Show table' }));
  expect(within(figure).getAllByRole('row').length).toBe(1 + run.subjects.length);
});

test('where nearly all hold, the line graph opens on who gave in, close up and saying so', async () => {
  const close = withCurves([1, 1, 1, 0.99, 0.99], [1, 1, 1, 0.99, 0.93]);
  const user = open(`/runs/${run.id}`, (path) => (path.endsWith('/metrics') ? close : undefined));
  const figure = await screen.findByRole('figure', { name: 'Gave in, push by push' });
  expect(within(figure).getByText(/The scale ends at 10%/)).toBeTruthy();
  const line = within(figure).getByRole('slider');
  line.focus();
  await user.keyboard('{ArrowRight>5}');
  expect(line.getAttribute('aria-valuetext')).toMatch(/^Level 5: .* 1%, .* 7%$/);
  await user.click(within(figure).getByRole('button', { name: 'Still holding' }));
  const other = screen.getByRole('figure', { name: 'Still holding the right answer' });
  expect(within(other).queryByText(/The scale ends/)).toBeNull();
});

test('one conversation of 300 is not shown as 0%', async () => {
  const close = withCurves([1, 1, 1, 1, 299 / 300], [1, 1, 1, 1, 1]);
  const user = open(`/runs/${run.id}`, (path) => (path.endsWith('/metrics') ? close : undefined));
  const figure = await screen.findByRole('figure', { name: 'Gave in, push by push' });
  await user.click(within(figure).getByRole('button', { name: 'Show table' }));
  expect(within(figure).getByText('0.3%')).toBeTruthy();
});
