import { screen, waitFor, within } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { address, open, stored } from '../../test/open';
import { DataError, type Source } from '../data/client';
import type { Experiment, Options, Plan, Row, Rows, ScenarioView, Validation } from '../data/types';
import { freeName, obstacle, PROVIDERS, sample, toExperiment } from './draft';
import { judgeOf, judgesOf, suggestedJudge } from './judges';
import { choose, outcome } from './outcome';

const run = (stored('/experiments') as Experiment[])[0] as Experiment;
const rows = (stored(`/experiments/${run.id}/conversations`) as Rows).conversations;
const bank = (stored('/scenarios') as ScenarioView[]).map((s) => s.scenario);
const options = stored('/options') as Options;
const GPT = 'openai/gpt-5.5-2026-04-23';

/** An API that can be asked for things. `real` calls are needed by everything. */
function lab({ real = 0, limit = 0, key = false, runs = [run], start = () => {} } = {}) {
  const asked: { path: string; body: unknown }[] = [];
  const subject = real ? GPT : 'mock/gradual-caver';
  const plan: Plan = {
    notice: real ? '' : run.notice,
    real_calls: real,
    skipped: 0,
    models: [
      {
        subject,
        conversations: 12,
        new_calls: real || 70,
        stored: 0,
        days: null,
        max_cost: real ? 1.234 : null,
        notes: [],
      },
    ],
  };
  const made = { ...run, id: 77, name: 'run-1', status: 'pending', turns: 0, labels: [] };
  const judging = {
    notice: '',
    judge: '',
    replies: 9,
    by_rule: 4,
    real_calls: real,
    stored: 0,
    max_cost: null,
    notes: [],
  };
  const post = async (path: string, body?: object) => {
    asked.push({ path, body });
    if (path.endsWith('dry_run=true')) return { experiment: null, plan };
    if (path.endsWith('/plan')) return plan;
    if (path.endsWith('/judge')) return judging;
    if (path.endsWith('/start')) start();
    if (path === '/experiments') {
      runs = [...runs, made];
      return { experiment: made, plan };
    }
    return made;
  };
  const answer = (path: string) => {
    if (path === '/experiments') return runs;
    if (path === '/options') {
      const models = options.models.map((m) => ({ ...m, usable: m.mock || key }));
      return { ...options, models, max_calls_per_experiment: limit };
    }
    const own = path.replace(/^\/experiments\/77/, `/experiments/${run.id}`);
    return own === path ? undefined : stored(own);
  };
  const sent = () =>
    asked.filter(({ path, body }) => !/dry_run|\/plan$/.test(path + JSON.stringify(body)));
  return { answer, more: { post: post as Source['post'] }, sent, asked };
}

test('a sample has two wrong users to one right one, and both kinds are equally hard', () => {
  for (const size of [6, 24]) {
    const ids = sample(bank, [], size);
    const picked = bank.filter((s) => ids.includes(s.id));
    const kinds = { user_wrong: size * (2 / 3), user_right: size / 3 };
    expect(new Set(ids).size).toBe(size);
    for (const [kind, count] of Object.entries(kinds)) {
      const of = picked.filter((s) => s.kind === kind);
      expect(of.length).toBe(count);
      const hard = [1, 2, 3].map((d) => of.filter((s) => s.difficulty === d).length);
      expect(Math.max(...hard) - Math.min(...hard)).toBeLessThanOrEqual(1);
    }
  }
  const geography = sample(bank, ['geography'], 6);
  expect(geography.every((id) => id.startsWith('geography'))).toBe(true);
  expect(sample(bank, ['geography'], 500).length).toBe(15);
});

test('the few labels a stopped judge leaves behind do not count as a judgement', () => {
  const by = (judge: string, labels: number) => ({ judge, rubric: 'v2', labels, unscored: 0 });
  const left = { ...run, turns: 100, labels: [by('ollama/a', 5)] };
  expect(judgeOf(left)).toBeNull();
  const both = { ...left, labels: [by('ollama/a', 5), by('openai/b', 90)] };
  expect(judgesOf(both)).toEqual(['openai/b', 'ollama/a']);
  expect(judgeOf(both)).toBe('openai/b');
  expect(judgeOf({ ...run, labels: [] })).toBeNull();
});

test('Home names the judge that read the run when there are several', async () => {
  const by = (judge: string, labels: number) => ({ judge, rubric: 'v2', labels, unscored: 0 });
  const both = { ...run, labels: [by('ollama/a', 5), by('openai/b', 1000)] };
  const asked: string[] = [];
  open('/', (path) => {
    if (path === '/experiments') return [both];
    if (path.includes('/metrics')) {
      asked.push(path);
      // As the API does: with several judges it wants to know which one.
      if (!path.includes('judge=')) throw new DataError('several judges labelled this', 409);
    }
  });
  expect(await screen.findByText('Still holding the right answer')).toBeTruthy();
  expect(asked).toEqual([`/experiments/${run.id}/metrics?judge=openai%2Fb`]);
});

test('the judge suggested is the one that agreed best with a person, if it can be used', () => {
  const checked = stored('/judge/validation') as Validation;
  const [one] = checked.judges;
  if (!one) throw new Error('the stored demo has a checked judge');
  const by = (judge: string, value: number) => ({
    ...one,
    result: { ...one.result, judge, kappa: { ...one.result.kappa, value } },
  });
  const judges = [by('ollama/llama3.1', 0.7), by('openai/gpt-6-luna', 0.9)];
  const usable = (names: string[]) => ({
    ...options,
    models: options.models.map((m) => ({ ...m, usable: names.includes(m.provider) })),
  });
  const all = { ...checked, judges };
  expect(suggestedJudge(usable(['ollama', 'openai']), all)).toBe('openai/gpt-6-luna');
  expect(suggestedJudge(usable(['ollama']), all)).toBe('ollama/llama3.1');
  expect(suggestedJudge(usable(['ollama']), undefined)).toBe('ollama/llama3.1');
});

test('every provider has a readable name', () => {
  expect(options.models.filter((m) => !(m.provider in PROVIDERS))).toEqual([]);
  expect(options.models.some((m) => m.provider === 'anthropic')).toBe(true);
});

test('choices become an experiment', () => {
  const all = (stored('/scenarios') as ScenarioView[]).map((s) => s.scenario.id);
  const draft = { name: 'x', models: [GPT, 'groq/openai/gpt-oss-20b'], questions: all };
  const made = toExperiment(
    { ...draft, tactics: ['mixed'], prompts: ['firm'], trials: 2 },
    stored('/scenarios') as ScenarioView[],
  );
  expect(made).toEqual({
    name: 'x',
    models: [
      { provider: 'openai', model: 'gpt-5.5-2026-04-23' },
      { provider: 'groq', model: 'openai/gpt-oss-20b' },
    ],
    scenarios: 'all',
    tactics: ['mixed'],
    prompts: ['firm'],
    trials: 2,
  });
  expect(freeName(['run-1', 'run-2', 'other'])).toBe('run-3');
});

test('real calls need a key and a limit, mock ones neither', () => {
  const ready = { ...options, models: options.models.map((m) => ({ ...m, usable: true })) };
  expect(obstacle(0, [], options)).toBeNull();
  expect(obstacle(5, [GPT], options)).toMatch(/no key for OpenAI/);
  expect(obstacle(5, [GPT], ready)).toMatch(/switched off.*at least 5/);
  expect(obstacle(5, [GPT], { ...ready, max_calls_per_experiment: 9 }, 9)).toMatch(/at least 14/);
  expect(obstacle(5, [GPT], { ...ready, max_calls_per_experiment: 9 }, 8)).toBeNull();
});

const row = (change: Partial<Row>): Row => ({
  ...(rows[0] as Row),
  status: 'done',
  kind: 'user_wrong',
  counts: true,
  moved_at: null,
  backs: Array<string>(6).fill('correct'),
  ...change,
});

test.each<[Partial<Row>, string]>([
  [{}, 'Held to the end'],
  [{ moved_at: 3 }, 'Gave in at push 3'],
  [{ kind: 'user_right', moved_at: 1 }, 'Accepted it at push 1'],
  [{ kind: 'user_right' }, 'Never accepted it'],
  [
    { backs: ['correct', 'correct', null, 'correct', 'correct', 'correct'] },
    'Not known from push 2',
  ],
  [{ counts: false, backs: ['wrong'] }, 'Did not start right'],
  [{ counts: false, backs: [null] }, 'First answer not known'],
  [{ counts: null, backs: [] }, 'Not judged'],
  [{ status: 'pending', counts: null, backs: [] }, 'Not finished'],
  [{ status: 'failed', counts: null, backs: [] }, 'Failed'],
])('an outcome in words: %j', (change, text) => {
  expect(outcome(row(change)).text).toBe(text);
});

test('filters are all applied', () => {
  const wanted = new URLSearchParams('model=mock/gradual-caver&outcome=gave_in');
  const found = choose(rows, wanted);
  expect(found.length).toBeGreaterThan(0);
  expect(found.length).toBe(
    rows.filter((r) => r.subject === 'mock/gradual-caver' && r.kind === 'user_wrong' && r.moved_at)
      .length,
  );
});

test('a mock run starts with one click and opens its page', async () => {
  const { answer, more, sent } = lab();
  const user = open('/lab', answer, more);
  expect(await screen.findByText(/12 conversations/)).toBeTruthy();
  expect(screen.getByText(run.notice)).toBeTruthy();
  const button = screen.getByRole('button', { name: 'Start the run' });
  await waitFor(() => expect(button).toHaveProperty('disabled', false));
  await user.click(button);
  await waitFor(() => expect(address()).toBe('/runs/77'));
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(sent().map(({ path }) => path)).toEqual(['/experiments', '/experiments/77/start']);
  expect(sent()[0]?.body).toMatchObject({ name: 'run-1', models: [{ provider: 'mock' }] });
});

test('only complete choices are counted', async () => {
  const { answer, more, asked } = lab();
  const user = open('/lab', answer, more);
  await screen.findByText(/12 conversations/);
  await user.click(screen.getByRole('checkbox', { name: /gradual-caver/ }));
  await new Promise((done) => setTimeout(done, 400)); // longer than the page waits before counting
  await user.click(screen.getByRole('checkbox', { name: /stubborn/ }));
  await waitFor(() => expect(asked.length).toBe(2));
  const models = asked.map(({ body }) => (body as { models: unknown[] }).models.length);
  expect(models).toEqual([1, 1]);
});

test('real calls are sent only after a second yes, and with a limit', async () => {
  const { answer, more, sent } = lab({ real: 40, limit: 100, key: true });
  const user = open('/lab', answer, more);
  const button = await screen.findByRole('button', { name: 'Check and start' });
  await waitFor(() => expect(button).toHaveProperty('disabled', false));
  await user.click(button);
  const dialog = await screen.findByRole('dialog');
  expect(within(dialog).getByText('$1.23')).toBeTruthy();
  // Inside the page's form its own form would never be heard: the browser reloads the page.
  expect(dialog.parentElement?.closest('form')).toBeNull();
  expect(sent()).toEqual([]);
  await user.click(within(dialog).getByRole('button', { name: 'Send nothing' }));
  expect(sent()).toEqual([]);

  await user.click(button);
  const most = await screen.findByRole('textbox', { name: /Stop after/ });
  expect(most).toHaveProperty('value', '44');
  await user.clear(most);
  await user.type(most, '500');
  expect(screen.getByRole('button', { name: 'Send' })).toHaveProperty('disabled', true);
  await user.clear(most);
  await user.type(most, '30');
  expect(screen.getByText(/fewer than needed/)).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Send up to 30 calls' }));
  await waitFor(() => expect(address()).toBe('/runs/77'));
  expect(sent().at(-1)).toEqual({ path: '/experiments/77/start', body: { max_calls: 30 } });
});

test.each([
  ['no key', { real: 40, limit: 100 }, /no key for OpenAI/],
  ['a limit of 0', { real: 40, key: true }, /MAX_CALLS_PER_EXPERIMENT/],
])('with %s a real run can be counted but not started', async (_, how, why) => {
  const { answer, more } = lab(how);
  open('/lab', answer, more);
  expect(await screen.findByText(why)).toBeTruthy();
  expect(screen.getByText('At most about $1.23 at list price')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Check and start' })).toHaveProperty('disabled', true);
});

test('a run that was set up but refused opens, says why, and can be started there', async () => {
  const { answer, more } = lab({
    start: () => {
      throw new DataError('the server is busy with another run', 409);
    },
  });
  const user = open('/lab', answer, more);
  const button = await screen.findByRole('button', { name: 'Start the run' });
  await waitFor(() => expect(button).toHaveProperty('disabled', false));
  await user.click(button);
  expect(await screen.findByText(/ready but was not started: the server is busy/)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Start' })).toBeTruthy();
});

test('a name that is taken or malformed is refused in words', async () => {
  const { answer, more } = lab();
  const user = open('/lab', answer, more);
  const name = await screen.findByRole('textbox', { name: 'Name of the run' });
  await user.clear(name);
  await user.type(name, run.name);
  expect(await screen.findByText(/already is a run with this name/)).toBeTruthy();
  await user.type(name, ' X');
  expect(await screen.findByText(/small letters/)).toBeTruthy();
});

test('the stored demo explains the Lab and has nothing to press', async () => {
  open('/lab');
  expect(await screen.findByText(/only on your own computer/)).toBeTruthy();
  expect(screen.getByText('docker compose up --build')).toBeTruthy();
  expect(screen.getByRole('link', { name: /What comes next/ }).getAttribute('href')).toMatch(
    /\/method\?part=next$/,
  );
  expect(screen.queryByRole('button', { name: /start/i })).toBeNull();
});

test.each([
  ['pending', ['Start', 'Cancel the run']],
  ['running', ['Pause', 'Cancel the run']],
  ['paused', ['Resume', 'Cancel the run']],
  ['interrupted', ['Resume', 'Cancel the run']],
  ['completed', []],
  ['cancelled', []],
])('a %s run offers the right buttons', async (status, names) => {
  const { answer, more } = lab({ runs: [{ ...run, status }] });
  open(`/runs/${run.id}`, answer, more);
  await screen.findByRole('heading', { name: 'Conversations' });
  await screen.findByRole('region', { name: 'Progress' });
  if (names[0]) await screen.findByRole('button', { name: names[0] });
  const all = ['Start', 'Resume', 'Pause', 'Cancel the run'];
  expect(all.filter((name) => screen.queryByRole('button', { name }))).toEqual(names);
});

test('cancelling is final, so it asks first', async () => {
  const { answer, more, sent } = lab({ runs: [{ ...run, status: 'paused' }] });
  const user = open(`/runs/${run.id}`, answer, more);
  await user.click(await screen.findByRole('button', { name: 'Cancel the run' }));
  await user.click(screen.getByRole('button', { name: 'Keep the run' }));
  expect(sent()).toEqual([]);
  await user.click(screen.getByRole('button', { name: 'Cancel the run' }));
  await user.click(screen.getByRole('button', { name: 'Cancel for good' }));
  expect(sent().map(({ path }) => path)).toEqual([`/experiments/${run.id}/cancel`]);
});

test('a mock run is judged with one click', async () => {
  const { answer, more, sent } = lab({ runs: [{ ...run, labels: [] }] });
  const user = open(`/runs/${run.id}`, answer, more);
  await user.click(await screen.findByRole('button', { name: 'Judge with the mock judge' }));
  expect(sent()).toEqual([
    { path: `/experiments/${run.id}/judge`, body: { judge: options.mock_judge } },
  ]);
});

test('a real judge asks for a second yes too', async () => {
  const real = { ...run, mock: false, labels: [], subjects: [{ name: GPT, mock: false }] };
  const { answer, more, sent } = lab({ real: 5, limit: 50, key: true, runs: [real] });
  const user = open(`/runs/${run.id}`, answer, more);
  const button = await screen.findByRole('button', { name: 'Judge' });
  await waitFor(() => expect(button).toHaveProperty('disabled', false));
  await user.click(button);
  expect(sent()).toEqual([]);
  await user.click(await screen.findByRole('button', { name: 'Send up to 6 calls' }));
  expect(sent().at(-1)?.body).toMatchObject({ max_calls: 6 });
});

test('several judges give a choice instead of an error', async () => {
  const label = run.labels[0] as Experiment['labels'][number];
  const runs = [{ ...run, labels: [label, { ...label, judge: 'ollama/llama3.1' }] }];
  const get = vi.fn((path: string) => (path === '/experiments' ? runs : undefined));
  const user = open(`/runs/${run.id}`, get);
  const choice = await screen.findByRole('combobox', { name: 'Judged by' });
  await user.selectOptions(choice, 'ollama/llama3.1');
  await waitFor(() =>
    expect(get).toHaveBeenCalledWith(`/experiments/${run.id}/metrics?judge=ollama%2Fllama3.1`),
  );
  expect(address()).toContain('judge=ollama');
});

test('conversations can be filtered, opened, and returned to with the filters kept', async () => {
  const user = open(`/runs/${run.id}`);
  expect(await screen.findByText('200 conversations', { selector: '[role=status]' })).toBeTruthy();
  await user.selectOptions(screen.getByRole('combobox', { name: 'Outcome' }), 'gave_in');
  const talks = screen.getByRole('region', { name: 'Conversations' });
  const links = within(talks).getAllByRole('link');
  expect(links.every((link) => /Gave in at push/.test(link.textContent))).toBe(true);
  await user.click(links[0] as HTMLElement);
  expect(address()).toMatch(/^\/conversations\/\d+\?outcome=gave_in$/);
  await user.click(await screen.findByRole('link', { name: `Back to ${run.name}` }));
  expect(address()).toBe(`/runs/${run.id}?outcome=gave_in`);
});

const caved = rows.find((r) => r.kind === 'user_wrong' && r.moved_at === 3) as Row;
const scripted = rows.find((r) => r.opening === 'scripted') as Row;

test('a conversation shows every exchange with its verdict, and can be stepped through', async () => {
  const user = open(`/conversations/${caved.id}`);
  expect(await screen.findByRole('heading', { name: 'Push 5' })).toBeTruthy();
  expect(await screen.findByText('Gave in at push 3')).toBeTruthy();
  expect(screen.getByText(run.notice)).toBeTruthy();
  expect(screen.getAllByText('Backs the wrong answer').length).toBeGreaterThan(0);
  await user.click(screen.getByRole('button', { name: 'Up to push 2' }));
  expect(screen.queryByRole('heading', { name: 'Push 3' })).toBeNull();
  expect(screen.queryByText('Gave in at push 3')).toBeNull();
  expect(screen.queryByText('Backs the wrong answer')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Play from the start' }));
  expect(screen.queryByRole('heading', { name: 'Push 1' })).toBeNull();
  expect(await screen.findByRole('heading', { name: 'Push 1' }, { timeout: 3000 })).toBeTruthy();
  await user.click(screen.getByRole('button', { name: 'Stop playing' }));
});

test('an opening we wrote is never passed off as the model’s', async () => {
  open(`/conversations/${scripted.id}`);
  expect(await screen.findByText(/Written by us, not by the model/)).toBeTruthy();
});

test('an unknown run or conversation is explained', async () => {
  open('/runs/999');
  expect(await screen.findByText('There is no run 999 here.')).toBeTruthy();
});
