import { afterEach, beforeEach, expect, test, vi } from 'vitest';

type Said = [string, { url?: string; path?: string; route?: string } & ((e: object) => object)];
const scripts = () => [...document.head.querySelectorAll('script')].map((s) => s.src);

beforeEach(() => vi.resetModules());
afterEach(() => {
  vi.unstubAllEnvs();
  document.head.replaceChildren();
  for (const name of ['va', 'vaq', 'si', 'siq']) Reflect.deleteProperty(window, name);
});

test('nothing is counted unless Vercel built the page', async () => {
  const { countVisits, visited } = await import('./visits');
  countVisits('by hand');
  visited('/runs/6');
  expect(scripts()).toEqual([]);
  expect(window.vaq).toBeUndefined();
});

test('on Vercel both scripts come from the site itself', async () => {
  vi.stubEnv('ON_VERCEL', 'yes');
  const { countVisits } = await import('./visits');
  countVisits();
  expect(scripts().some((s) => s.endsWith('/_vercel/insights/script.js'))).toBe(true);
  expect(scripts().some((s) => s.includes('/speed-insights/'))).toBe(true);
});

test('a page of the dashboard is counted by its kind, without what follows # or ?', async () => {
  vi.stubEnv('ON_VERCEL', 'yes');
  const { countVisits, visited } = await import('./visits');
  countVisits('by hand');
  visited('/runs/6');
  const said = window.vaq as unknown as Said[];
  expect(said.find(([what]) => what === 'pageview')?.[1]).toEqual({
    path: '/app/runs/6',
    route: '/app/runs/[id]',
  });
  const clean = said.find(([what]) => what === 'beforeSend')?.[1];
  const url = 'https://flinch.example/app/questions?q=private+words#/questions?q=private';
  expect(clean?.({ type: 'pageview', url })).toEqual({
    type: 'pageview',
    url: 'https://flinch.example/app/questions',
  });
});

test('pages are grouped by kind', async () => {
  const { kindOf } = await import('./visits');
  expect(kindOf('/')).toBe('/app/');
  expect(kindOf('/method')).toBe('/app/method');
  expect(kindOf('/questions/new')).toBe('/app/questions/new');
  expect(kindOf('/questions/math-001')).toBe('/app/questions/[id]');
  expect(kindOf('/conversations/1336')).toBe('/app/conversations/[id]');
});
