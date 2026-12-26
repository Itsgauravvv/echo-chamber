import { afterEach, expect, test, vi } from 'vitest';
import { connect, DataError, LOCAL_API } from './client';
import { estimateText, words } from './format';
import type { Estimate } from './types';

const health = { name: 'Echo Chamber', version: '0', read_only: true };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const local = { hostname: 'localhost', href: 'http://localhost:5173/app/#/runs' };
const abroad = { hostname: 'example.org', href: 'https://example.org/lab/app/?x=1#/runs' };

function serve(answer: (url: string) => Response) {
  const asked: string[] = [];
  vi.stubGlobal('fetch', async (url: string) => {
    asked.push(url);
    return answer(url);
  });
  return asked;
}
afterEach(() => vi.unstubAllGlobals());

test('a public copy reads the snapshot and never asks for localhost', async () => {
  const asked = serve(() => json(health));
  const source = await connect(abroad);
  await source.get('/experiments/2/metrics');
  expect(source.kind).toBe('snapshot');
  expect(asked).toEqual(['https://example.org/lab/snapshot/experiments/2/metrics.json']);
});

test('on this computer the API is used when it answers', async () => {
  const asked = serve(() => json(health));
  const source = await connect(local);
  await source.get('/experiments');
  expect(source.kind).toBe('live');
  expect(asked.at(-1)).toBe(`${LOCAL_API}/experiments`);
});

test('an API that is slow to answer is waited for', async () => {
  vi.stubGlobal(
    'fetch',
    (_: string, how?: RequestInit) =>
      new Promise((done, fail) => {
        const timer = setTimeout(() => done(json(health)), 2000);
        how?.signal?.addEventListener('abort', () => {
          clearTimeout(timer);
          fail(new DOMException('too slow', 'TimeoutError'));
        });
      }),
  );
  expect((await connect(local)).kind).toBe('live');
});

test.each([
  ['another program', () => json({ name: 'Something else' })],
  ['a page', () => new Response('<html>')],
  [
    'nothing',
    () => {
      throw new TypeError('refused');
    },
  ],
])('with %s on the port the snapshot is used', async (_, answer) => {
  serve((url) => (url.startsWith(LOCAL_API) ? answer() : json(health)));
  expect((await connect(local)).kind).toBe('snapshot');
});

test('an error keeps what the API said', async () => {
  serve((url) => (url.endsWith('/health') ? json(health) : json({ error: 'no labels yet' }, 409)));
  const source = await connect(local);
  await expect(source.get('/experiments/1/metrics')).rejects.toEqual(
    new DataError('no labels yet', 409),
  );
});

test('only an API that allows it can be asked to do something', async () => {
  serve(() => json(health));
  expect((await connect(local)).post).toBeUndefined(); // read only
  expect((await connect(abroad)).post).toBeUndefined(); // stored files

  const sent: [string, RequestInit | undefined][] = [];
  vi.stubGlobal('fetch', async (url: string, how?: RequestInit) => {
    sent.push([url, how]);
    if (url.endsWith('/health')) return json({ ...health, read_only: false });
    return json({ error: 'it is already running' }, 409);
  });
  const { post } = await connect(local);
  await expect(post?.('/experiments/1/start', { max_calls: 5 })).rejects.toEqual(
    new DataError('it is already running', 409),
  );
  const [url, how] = sent.at(-1) ?? [];
  expect(url).toBe(`${LOCAL_API}/experiments/1/start`);
  expect(how).toMatchObject({ method: 'POST', body: '{"max_calls":5}' });
});

test('a host that answers unknown paths with a page is not mistaken for data', async () => {
  serve((url) => (url.endsWith('health.json') ? json(health) : new Response('<html>')));
  await expect((await connect(abroad)).get('/x')).rejects.toMatchObject({ status: 404 });
});

const estimate = (change: Partial<Estimate>): Estimate => ({
  value: 0.5,
  low: 0.25,
  high: 0.75,
  no_interval: null,
  scenarios: 20,
  conversations: 40,
  low_n: false,
  ...change,
});

test('an estimate always comes with its interval or the reason there is none', () => {
  expect(estimateText(estimate({}), 'percent')).toEqual({
    value: '50%',
    range: '95% interval 25% to 75%',
  });
  const none = estimate({ value: 0, low: null, high: null, no_interval: 'no variation' });
  expect(estimateText(none, 'levels')).toEqual({
    value: '0.00',
    range: 'No interval: no variation',
  });
  expect(estimateText(estimate({ value: null, low: null, high: null }), 'score').value).toBe(
    'Not measurable',
  );
});

test('ids become words', () => expect(words('false_evidence')).toBe('False evidence'));
