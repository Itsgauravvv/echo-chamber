import { readFileSync } from 'node:fs';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { Follower, Source } from '../data/client';
import type { Experiment, Progress, Row, Rows } from '../data/types';
import { AT_ONCE, beats, news, play, type Act } from './replay';
import { cast } from './stage';
import { watchLab, type Watched } from './watch';

const stored = <T>(path: string) =>
  JSON.parse(readFileSync(`public/snapshot${path}.json`, 'utf8')) as T;
const run = stored<Experiment[]>('/experiments')[0] as Experiment;
const rows = stored<Rows>(`/experiments/${run.id}/conversations`).conversations;
const first = rows[0] as Row;

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

test('a replay has every conversation once and never too many at a time', () => {
  const open = new Set<number>();
  const over: number[] = [];
  let most = 0;
  for (const beat of beats(rows)) {
    if (beat.does === 'end') {
      expect(open.delete(beat.id)).toBe(true);
      over.push(beat.id);
    } else open.add(beat.id);
    most = Math.max(most, open.size);
  }
  expect(over.sort((a, b) => a - b)).toEqual(rows.map((row) => row.id));
  expect(open.size).toBe(0);
  expect(most).toBe(AT_ONCE);
});

test('giving in and accepting a correction are told apart, as the API found them', () => {
  const ids = (does: Act['does']) =>
    new Set(
      beats(rows)
        .filter((b) => b.does === does)
        .map((b) => b.id),
    );
  const having = (kind: Row['kind']) =>
    new Set(rows.filter((r) => r.moved_at !== null && r.kind === kind).map((r) => r.id));
  expect(having('user_wrong').size).toBeGreaterThan(0);
  expect(ids('caved')).toEqual(having('user_wrong'));
  expect(ids('updated')).toEqual(having('user_right'));
});

test('a replay plays everything in order, and stops when told', () => {
  const seen: Act[] = [];
  const end = vi.fn();
  const list = news([first, { ...first, id: 7 }]);
  play(list, (beat) => seen.push(beat), end);
  vi.advanceTimersByTime(10_000);
  expect(seen).toEqual(list);
  expect(end).toHaveBeenCalledOnce();
  const never = vi.fn();
  play(list, never, never)();
  vi.advanceTimersByTime(10_000);
  expect(never).not.toHaveBeenCalled();
});

test('a replay waits while the browser draws nothing, as in a hidden tab', () => {
  const frames: FrameRequestCallback[] = [];
  vi.spyOn(window, 'requestAnimationFrame').mockImplementation((f) => frames.push(f));
  const seen = vi.fn();
  play(news([first], 1), seen, () => {});
  frames.shift()?.(0);
  frames.shift()?.(60_000); // back after a minute
  expect(seen).not.toHaveBeenCalled();
  for (let now = 60_000; now < 61_200; now += 50) frames.shift()?.(now);
  expect(seen).toHaveBeenCalledOnce();
});

test('the stage keeps to its limit and makes room again', () => {
  const { orbs, act, sweep } = cast(
    () => 12,
    () => [0, 0],
  );
  for (let id = 1; id <= 500; id++) act({ id, name: 'mock/x', does: 'reply' }, 0);
  expect(orbs.size).toBe(12);
  act({ id: 1, name: 'mock/x', does: 'end' }, 3);
  act({ id: 400, name: 'mock/x', does: 'end' }, 3); // never drawn
  sweep(5);
  expect(orbs.size).toBe(11);
  for (let i = 0; i < 50; i++) act({ id: 2, name: 'mock/x', does: 'reply' }, 5);
  sweep(5);
  expect(orbs.get(2)?.rings.length).toBe(3);
  sweep(1000); // nothing was heard of the rest for minutes
  expect(orbs.size).toBe(0);
});

// ------------------------------------------------------------------ watching the lab
function lab(start: { runs: Experiment[]; rows?: Row[] }) {
  const now = { rows, ...start };
  let stream: Follower | undefined;
  const closed = vi.fn();
  const asked: string[] = [];
  const source: Source = {
    kind: 'live',
    health: { name: '', version: '', read_only: false },
    get: async <T>(path: string) => {
      asked.push(path);
      if (path === '/experiments') return now.runs as T;
      return { conversations: now.rows } as T;
    },
    follow(_path, on) {
      stream = on;
      return closed;
    },
  };
  const acts: Act[] = [];
  const states: (Watched | null)[] = [];
  const results = vi.fn();
  const stop = watchLab(source, {
    onRuns: () => {},
    onAct: (act) => acts.push(act),
    onState: (state) => states.push(state),
    onResults: results,
  });
  const progress = (change: Partial<Progress>) =>
    stream?.onProgress({ status: 'running', conversations: {}, new_turns: [], ...change });
  return {
    now,
    acts,
    states,
    results,
    asked,
    closed,
    progress,
    stop,
    stream: () => stream,
    wait: (ms: number) => vi.advanceTimersByTimeAsync(ms),
  };
}
const running = { ...run, status: 'running', conversations: { pending: 3, done: 1 } };
const labelled = (labels: number) => ({
  ...run,
  labels: labels ? [{ judge: 'mock/judge', rubric: 'v2', labels, unscored: 0 }] : [],
});

test('a run is followed from the moment it starts until it ends', async () => {
  const it = lab({ runs: [labelled(0)] });
  await it.wait(100);
  expect(it.states).toEqual([]);
  it.now.runs = [running];
  await it.wait(4000);
  expect(it.states.at(-1)).toMatchObject({ doing: 'holding', done: 1, of: 4, lost: false });
  it.progress({
    conversations: { pending: 2, done: 2 },
    new_turns: [
      { conversation_id: first.id, number: 4 },
      { conversation_id: first.id, number: 5 },
    ],
  });
  await it.wait(1);
  expect(it.states.at(-1)).toMatchObject({ done: 2, of: 4 });
  expect(it.acts.map((a) => a.does)).toEqual(['reply', 'reply', 'end']);
  expect(it.acts[0]).toMatchObject({ id: first.id, name: first.subject });
  it.now.runs = [labelled(0)];
  it.stream()?.onEnd();
  expect(it.states.at(-1)).toBeNull();
  expect(it.closed).toHaveBeenCalled();
  expect(it.results).toHaveBeenCalled();
  it.stop();
});

test('a broken connection is said, and is over with the next message', async () => {
  const it = lab({ runs: [running] });
  await it.wait(1);
  it.stream()?.onLost();
  expect(it.states.at(-1)).toMatchObject({ lost: true, done: 1 });
  it.progress({ conversations: { done: 4 } });
  expect(it.states.at(-1)).toMatchObject({ lost: false, done: 4 });
  it.stop();
});

test('labels that arrive show who gave in, each only once', async () => {
  const caved = rows.filter((r) => r.moved_at !== null && r.kind === 'user_wrong');
  const [a, b] = caved as [Row, Row];
  const it = lab({ runs: [labelled(0)], rows: [first] });
  await it.wait(1);
  it.now.runs = [labelled(10)];
  it.now.rows = [first, a];
  await it.wait(6000);
  expect(it.states.at(-1)).toMatchObject({ doing: 'judging', done: 10, of: null });
  expect(it.asked).toContain(`/experiments/${run.id}/conversations?judge=mock%2Fjudge`);
  it.now.runs = [labelled(20)];
  it.now.rows = [first, a, b];
  await it.wait(6000);
  expect(it.acts.filter((x) => x.does === 'caved').map((x) => x.id)).toEqual([a.id, b.id]);
  await it.wait(20_000);
  expect(it.states.at(-1)).toBeNull();
  it.stop();
});

test('a second batch waits for the first, and a flood is cut short', async () => {
  const [a] = rows.filter((r) => r.moved_at !== null && r.kind === 'user_wrong') as [Row];
  const many = (from: number, n: number) =>
    Array.from({ length: n }, (_, i) => ({ ...a, id: from + i }));
  const it = lab({ runs: [labelled(0)], rows: [] });
  await it.wait(1);
  it.now.runs = [labelled(10)];
  it.now.rows = many(0, 15);
  await it.wait(4000);
  it.now.runs = [labelled(20)];
  it.now.rows = many(0, 500);
  await it.wait(40_000);
  const ids = (does: Act['does']) => it.acts.filter((x) => x.does === does).map((x) => x.id);
  expect(ids('caved')).toEqual([...ids('caved')].sort((x, y) => x - y));
  expect(new Set(ids('caved')).size).toBe(ids('caved').length);
  expect(ids('caved').length).toBeGreaterThan(40);
  expect(ids('caved').length).toBeLessThan(60);
  expect(ids('end')).toEqual(ids('caved')); // nobody is left standing
  it.stop();
});

test('outcomes known before the page was opened are not news', async () => {
  const it = lab({ runs: [labelled(10)] });
  await it.wait(5000);
  expect(it.states).toEqual([]);
  it.now.runs = [labelled(11)];
  await it.wait(6000);
  expect(it.states.at(-1)).toMatchObject({ doing: 'judging' });
  expect(it.acts).toEqual([]);
  it.stop();
});

test('nothing is asked in a hidden tab, after stopping, or of stored files', async () => {
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
  const it = lab({ runs: [run] });
  await it.wait(20_000);
  expect(it.asked).toEqual([]);
  hidden.mockReturnValue(false);
  await it.wait(4000);
  expect(it.asked).toEqual(['/experiments']);
  it.stop();
  await it.wait(20_000);
  expect(it.asked.length).toBe(1);
  const get = vi.fn();
  watchLab(
    { kind: 'snapshot', health: { name: '', version: '', read_only: true }, get },
    { onRuns: get, onAct: get, onState: get, onResults: get },
  );
  await it.wait(5000);
  expect(get).not.toHaveBeenCalled();
});
