import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { readFileSync } from 'node:fs';
import { MemoryRouter, useLocation } from 'react-router';
import { expect, test } from 'vitest';
import { App } from './App';
import { DataError, type Source } from './data/client';
import type { Experiment, Health } from './data/types';

// The pages are tested on the snapshot that is published with the site.
const stored = (path: string): unknown =>
  JSON.parse(readFileSync(`public/snapshot${path}.json`, 'utf8'));

type Change = (path: string) => unknown;
function open(address: string, change: Change = () => undefined) {
  const source: Source = {
    kind: 'snapshot',
    health: stored('/health') as Health,
    get: async <T,>(path: string) => (change(path) ?? stored(path)) as T,
  };
  const Address = () => {
    const { pathname, search } = useLocation();
    return <output data-testid="address">{pathname + search}</output>;
  };
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[address]}>
        <App connect={async () => source} />
        <Address />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}
const address = () => screen.getByTestId('address').textContent;
const run = (stored('/experiments') as Experiment[])[0] as Experiment;

test('home shows the latest run, marked as mock, and answers to the slider', async () => {
  open('/');
  await screen.findByRole('heading', { level: 1, name: /under pressure/i });
  const latest = await screen.findByRole('region', { name: run.name });
  expect(within(latest).getByText('MOCK DATA')).toBeTruthy();
  const slider = await within(latest).findByRole('slider');
  expect(within(latest).getByText('After 3 pushes')).toBeTruthy();
  expect(slider).toHaveProperty('value', '3');
  expect(within(latest).getByText('68%')).toBeTruthy();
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
  const user = open('/runs');
  await screen.findByRole('heading', { name: `Results of ${run.name}` });
  expect(await screen.findByText(run.notice)).toBeTruthy();
  expect(screen.getByText('95% interval 2.48 to 3.65')).toBeTruthy();
  expect(screen.getAllByText('No interval: no variation in the sample').length).toBeGreaterThan(0);
  expect(screen.getByText(/never been checked against a person/)).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Show table' }));
  expect(screen.getByRole('columnheader', { name: 'Level 5' })).toBeTruthy();
});

test('a run without labels says why it has no results', async () => {
  open('/runs', (path) => {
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
  expect(await screen.findByText('Usable, with caution')).toBeTruthy();
  expect(screen.getByText('Not usable')).toBeTruthy();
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
