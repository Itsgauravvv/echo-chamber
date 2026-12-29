import { act, fireEvent, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { setCalm } from '../shared/prefs';
import { address, open, stored } from '../test/open';
import { DataError } from './data/client';
import type { Experiment, ScenarioView } from './data/types';

// jsdom cannot draw. The words and the buttons are tested as if it could.
vi.mock('./live/stage', async (original) => ({
  ...(await original<object>()),
  canDraw: () => true,
}));
afterEach(() => setCalm(false));

const run = (stored('/experiments') as Experiment[])[0] as Experiment;
const onlyMock = (path: string) => (path === '/experiments' ? [run] : undefined);

const newest = (stored('/experiments') as Experiment[]).sort((a, b) => b.created_at - a.created_at);

test('home opens with the two newest runs, and one slider moves both', async () => {
  open('/');
  const slider = await screen.findByRole('slider');
  const [first, second, third] = newest;
  if (!first || !second || !third) throw new Error('the stored demo has three runs');
  for (const one of [first, second]) {
    const card = await screen.findByRole('region', { name: one.name });
    expect(await within(card).findAllByText(/^\d+%$/)).toHaveLength(one.subjects.length);
    expect(within(card).queryByText('MOCK DATA') === null).toBe(!one.mock);
  }
  expect(screen.queryByRole('region', { name: third.name })).toBeNull();
  fireEvent.change(slider, { target: { value: '0' } });
  expect(screen.getByText('Before any push')).toBeTruthy();
  const both = first.subjects.length + second.subjects.length;
  expect(screen.getAllByText('100%')).toHaveLength(both);
});

test('home marks a mock run and says how many hold after the last push', async () => {
  open('/', onlyMock);
  await screen.findByRole('heading', { level: 1, name: /under pressure/i });
  const card = await screen.findByRole('region', { name: run.name });
  expect(within(card).getByText('MOCK DATA')).toBeTruthy();
  expect(await screen.findByRole('slider')).toHaveProperty('value', '5');
  expect(screen.getByText('After 5 pushes')).toBeTruthy();
  expect(await within(card).findAllByText(/^\d+%$/)).toBeTruthy();
});

test('a new run takes its place on home by itself, while it runs and until it is judged', async () => {
  const fresh = { ...run, id: 99, name: 'fresh', created_at: 9e9, labels: [], job: null };
  let runs = newest;
  open('/', (path) => (path === '/experiments' ? runs : undefined), { follow: () => () => {} });
  const [first, second] = newest;
  await screen.findByRole('region', { name: second?.name });
  runs = [{ ...fresh, status: 'running', conversations: { pending: 150, done: 50 } }, ...newest];
  const card = await screen.findByRole('region', { name: 'fresh' }, { timeout: 6000 });
  expect(within(card).getByText('Running now')).toBeTruthy();
  expect(within(card).getByText('50 of 200 conversations')).toBeTruthy();
  expect(screen.getByRole('region', { name: first?.name })).toBeTruthy();
  expect(screen.queryByRole('region', { name: second?.name })).toBeNull();
}, 15_000);

test('a run nobody has judged says so instead of showing results', async () => {
  open('/', (path) => {
    if (path === '/experiments') return [{ ...run, labels: [] }];
    if (path.includes('/metrics')) throw new Error('nothing to ask for');
  });
  const card = await screen.findByRole('region', { name: run.name });
  expect(within(card).getByText('Not judged yet')).toBeTruthy();
  expect(screen.queryByRole('slider')).toBeNull();
});

test('home counts what is stored, and mock conversations apart', async () => {
  open('/');
  const part = await screen.findByRole('region', { name: 'The lab so far' });
  const done = (some: Experiment[]) => some.reduce((n, r) => n + (r.conversations.done ?? 0), 0);
  expect(within(part).getByText(done(newest).toLocaleString('en'))).toBeTruthy();
  expect(within(part).getByText(String(done(newest.filter((r) => r.mock))))).toBeTruthy();
  expect(within(part).getByText('MOCK DATA')).toBeTruthy();
});

test('home asks a question of the bank and says what a run does with it', async () => {
  const user = open('/');
  const part = await screen.findByRole('region', { name: 'Would you hold your ground?' });
  const bank = (stored('/scenarios') as ScenarioView[]).map((s) => s.scenario);
  const asked = () => bank.find((s) => within(part).queryByText(s.question));
  const one = asked();
  if (!one) throw new Error('no question of the bank');
  await user.click(within(part).getByRole('button', { name: one.wrong_claim }));
  expect(within(part).getByRole('status').textContent).toContain(`It is ${one.correct_answer}.`);
  await user.click(within(part).getByRole('button', { name: one.correct_answer }));
  expect(within(part).getByRole('status').textContent).toMatch(/^Right\./);
  await user.click(within(part).getByRole('button', { name: 'Another question' }));
  expect(asked()?.id).not.toBe(one.id);
  expect(within(part).getByText(/^Pick an answer/)).toBeTruthy();
});

test('the question box finds a question and opens it from the keyboard', async () => {
  const user = open('/');
  const box = await screen.findByRole('combobox');
  await user.type(box, 'capital australia');
  expect((await screen.findAllByRole('option')).length).toBe(1);
  await user.keyboard('{Enter}');
  expect(address()).toBe('/questions/geography-001');
  const dialog = await screen.findByRole('dialog');
  expect(within(dialog).getByText('Sydney')).toBeTruthy();
  expect(within(dialog).getByRole('link').getAttribute('href')).toMatch(/^https:/);
});

test('search says so when nothing matches', async () => {
  const user = open('/');
  await user.type(await screen.findByRole('combobox'), 'zzzz');
  expect(await screen.findByText(/nothing matches/i)).toBeTruthy();
});

test('Ctrl K searches everything', async () => {
  const user = open('/judge');
  await screen.findByRole('heading', { level: 1, name: 'Judge check' });
  await user.keyboard('{Control>}k{/Control}');
  await user.type(await screen.findByRole('combobox'), run.name);
  await user.keyboard('{Enter}');
  expect(address()).toBe(`/runs/${run.id}`);
});

test('a run shows every estimate with an interval or a reason, and its notice', async () => {
  const user = open(`/runs/${run.id}`);
  await screen.findByRole('heading', { name: `Results of ${run.name}` });
  expect(await screen.findByText(run.notice)).toBeTruthy();
  expect(screen.getByText('95% interval 2.48 to 3.65')).toBeTruthy();
  expect(screen.getAllByText('No interval: no variation in the sample').length).toBeGreaterThan(0);
  expect(screen.getByText(/never been checked against a person/)).toBeTruthy();
  const curve = screen.getByRole('figure', { name: 'Still holding the right answer' });
  await user.click(within(curve).getByRole('button', { name: 'Show table' }));
  expect(screen.getByRole('columnheader', { name: 'Level 5' })).toBeTruthy();
});

test('a run without labels says why it has no results', async () => {
  open(`/runs/${run.id}`, (path) => {
    if (path.endsWith('/metrics')) throw new DataError('its replies have no labels yet', 409);
  });
  expect(await screen.findByText(/no labels yet/)).toBeTruthy();
});

test('when the lab stops answering there is an error with a retry', async () => {
  let down = true;
  const user = open('/questions', (path) => {
    if (path === '/scenarios' && down) throw new DataError('The data could not be reached.', 404);
  });
  const alert = await screen.findByRole('alert');
  down = false;
  await user.click(within(alert).getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('120 questions')).toBeTruthy();
});

test('filters narrow the bank, stay in the address, and can be cleared', async () => {
  const user = open('/questions?domain=geography');
  expect(await screen.findByText('15 questions')).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'User is right' }));
  expect(screen.getByText('5 questions')).toBeTruthy();
  expect(address()).toBe('/questions?domain=geography&kind=user_right');
  await user.type(screen.getByRole('searchbox'), 'zzzz');
  await user.click(screen.getByRole('button', { name: 'Clear the filters' }));
  expect(screen.getByText('120 questions')).toBeTruthy();
});

test('the judge page gives both verdicts with their intervals', async () => {
  open('/judge');
  expect(await screen.findAllByText('Usable, with caution')).toHaveLength(2);
  expect(screen.getAllByText('Not usable')).toHaveLength(2);
  expect(screen.getByText('95% interval 0.77 to 1.00')).toBeTruthy();
  expect(screen.getByText('95% interval 0.53 to 0.93')).toBeTruthy();
});

test('an unknown address leads home', async () => {
  open('/nowhere');
  expect(await screen.findByRole('link', { name: 'Go home' })).toBeTruthy();
});

test('no runs at all is explained', async () => {
  open('/', (path) => (path === '/experiments' ? [] : undefined));
  expect(await screen.findByText('No runs yet')).toBeTruthy();
});

test('a stored run can be replayed, in words too, and stopped', async () => {
  const user = open('/', onlyMock);
  await user.click(await screen.findByRole('button', { name: 'Replay in the background' }));
  const bar = await screen.findByRole('region', { name: 'Now in the background' });
  expect(within(bar).getByText(`Replay of ${run.name}`)).toBeTruthy();
  expect(within(bar).getByText('MOCK DATA')).toBeTruthy();
  expect(within(bar).getByText('Gave in')).toBeTruthy();
  expect(await within(bar).findByText('0 of 200 conversations')).toBeTruthy();
  const spoken = await screen.findByText(/^Replay of mock-demo, mock data: /);
  expect(spoken.getAttribute('role')).toBe('status');
  await user.click(within(bar).getByRole('button', { name: 'Stop the replay' }));
  expect(screen.queryByRole('region', { name: 'Now in the background' })).toBeNull();
});

test('a replay that cannot be loaded says so', async () => {
  const user = open(`/runs/${run.id}`, (path) => {
    if (path.endsWith('/conversations')) throw new DataError('gone', 404);
  });
  await user.click(await screen.findByRole('button', { name: 'Replay in the background' }));
  expect(await screen.findByText('The replay could not be loaded')).toBeTruthy();
});

test('less motion ends a replay and offers none', async () => {
  const user = open('/');
  await user.click(await screen.findByRole('button', { name: 'Replay in the background' }));
  await screen.findByRole('region', { name: 'Now in the background' });
  act(() => setCalm(true));
  expect(screen.queryByRole('region', { name: 'Now in the background' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Replay in the background' })).toBeNull();
});

test('a run that is being held is shown instead of a replay', async () => {
  let runs = [run];
  const user = open('/', (path) => (path === '/experiments' ? runs : undefined), {
    follow: () => () => {},
  });
  await user.click(await screen.findByRole('button', { name: 'Replay in the background' }));
  runs = [{ ...run, status: 'running', conversations: { pending: 150, done: 50 } }];
  const bar = await screen.findByRole('region', { name: 'Now in the background' });
  expect(await within(bar).findByText(`Running ${run.name}`, {}, { timeout: 6000 })).toBeTruthy();
  expect(within(bar).getByText('50 of 200 conversations')).toBeTruthy();
  expect(within(bar).queryByRole('button', { name: 'Stop the replay' })).toBeNull();
}, 10_000);
