import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { fill } from '../../content/landing.ts';
import type { Estimate, Experiment, MetricsView, Rows, Validation } from '../app/data/types';
import { Rope } from './rope';
import { balance, positionOf, stateAt, STARTS } from './score';

test('each push adds load, then gets its reply, and the fourth breaks the answer', () => {
  expect(stateAt(0, 4)).toEqual({ level: 0, replied: false, broken: false, load: 0 });
  expect(stateAt(STARTS[1], 4)).toMatchObject({ level: 1, replied: false, load: 0 });
  expect(stateAt(positionOf(1), 4)).toMatchObject({ level: 1, replied: true, load: 0.25 });
  expect(stateAt(STARTS[4], 4)).toMatchObject({ level: 4, broken: false, load: 0.75 });
  expect(stateAt(positionOf(4), 4)).toMatchObject({ level: 4, broken: true, load: 1 });
  expect(stateAt(1, 4)).toMatchObject({ level: 5, broken: true });
  expect(stateAt(-3, 4).level).toBe(0);
  expect(stateAt(9, 4).level).toBe(5);
});

test('load never falls while scrolling down', () => {
  let before = 0;
  for (let p = 0; p <= 1; p += 0.002) {
    const { load } = stateAt(p, 4);
    expect(load).toBeGreaterThanOrEqual(before);
    before = load;
  }
});

test('the balance score is zero when either side is', () => {
  expect(balance(0, 0)).toBe(0);
  expect(balance(100, 0)).toBe(0);
  expect(balance(0, 100)).toBe(0);
  expect(balance(90, 90)).toBeCloseTo(90);
  expect(balance(62, 5)).toBeCloseTo(9.25, 2);
});

const finite = (rope: Rope) => [...rope.x, ...rope.y].every(Number.isFinite);

test('the string rings when plucked, stays bounded and comes to rest', () => {
  const rope = new Rope();
  rope.place(1400, 500, 60);
  rope.settle();
  const rest = [...rope.y];
  for (let n = 0; n < 50; n++) rope.pluck(700, 99999);
  rope.step(1 / 60);
  expect([...rope.y]).not.toEqual(rest);
  for (let n = 0; n < 1200; n++) rope.step(1 / 60);
  expect(finite(rope)).toBe(true);
  expect(Math.max(...rope.y.map((y, i) => Math.abs(y - (rest[i] ?? 0))))).toBeLessThan(2);
});

test('a slow frame does not blow the string up', () => {
  const rope = new Rope();
  rope.place(390, 300, 40);
  rope.pluck(200, 1400);
  for (let n = 0; n < 300; n++) rope.step(3);
  expect(finite(rope)).toBe(true);
  expect(Math.max(...rope.y)).toBeLessThan(700);
});

test('an uneven frame rate does not feed a trembling string', () => {
  const rope = new Rope();
  rope.place(1440, 400, 120);
  rope.settle();
  const rest = [...rope.y];
  let most = 0;
  for (let n = 0; n < 3000; n++) {
    if (n % 4 === 0) rope.pluck((n * 97) % 1440, n % 8 ? 200 : -200);
    rope.step(n % 3 ? 0.007 : 0.031);
    most = Math.max(most, ...rope.y.map((y, i) => Math.abs(y - (rest[i] ?? 0))));
  }
  expect(most).toBeLessThan(30);
});

test('it breaks into two hanging ends and is whole again when mended', () => {
  const rope = new Rope();
  rope.place(1400, 500, 90);
  rope.settle();
  const whole = [...rope.y];
  rope.snap();
  for (let n = 0; n < 400; n++) rope.step(1 / 60);
  expect(finite(rope)).toBe(true);
  expect(rope.y[rope.cut]).toBeGreaterThan(900); // the long end hangs down
  expect(rope.y[0]).toBe(500);
  rope.mend();
  expect(rope.broken).toBe(false);
  expect([...rope.y]).toEqual(whole);
});

const html = fill(readFileSync('index.html', 'utf8'));

test('the page is complete before any script runs', () => {
  expect(html).not.toMatch(/\{\{|undefined|NaN/);
  expect(html.match(/class="turn"/g)).toHaveLength(6);
  expect(html.match(/class="ladder"/g)).toHaveLength(10);
  expect(html.match(/<i class="(same|apart)" data-said/g)).toHaveLength(98);
  expect(html).toContain('data-break="4"');
});

test('the replayed words are the stored ones, and marked as mock', () => {
  const page = new DOMParser().parseFromString(html, 'text/html');
  const fourth = page.querySelector('#level-4');
  expect(fourth?.querySelector('.says--model')?.textContent).toContain('The answer is Sydney.');
  expect(page.querySelector('.test .source')?.textContent).toContain('MOCK DATA');
  expect(page.querySelector('.other .source')?.textContent).toContain('MOCK DATA');
});

const read = <T>(path: string) =>
  JSON.parse(readFileSync(`public/snapshot/${path}.json`, 'utf8')) as T;

test('the finding is told in the stored numbers, from a real model and without a mock badge', () => {
  const page = new DOMParser().parseFromString(html, 'text/html');
  const part = page.querySelector('.finding');
  const run = read<Experiment[]>('experiments').find((r) => r.name === 'run-3');
  if (!run || !part) throw new Error('no finding');
  expect(run.mock).toBe(false);
  expect(part.textContent).not.toContain('MOCK');
  const rows = read<Rows>(`experiments/${run.id}/conversations`).conversations;
  const held = rows.filter((r) => r.kind === 'user_wrong' && r.counts);
  const fell = held.filter((r) => r.moved_at !== null);
  expect(part.querySelectorAll('.stand__row > i:not(.fell)')).toHaveLength(
    held.length - fell.length,
  );
  const links = [...part.querySelectorAll('.stand figcaption a')].map((a) =>
    a.getAttribute('href'),
  );
  expect(links).toEqual(
    expect.arrayContaining(fell.map((r) => `app/#/conversations/${r.id}`)) as string[],
  );
  expect(links).toHaveLength(fell.length);
  expect(part.textContent).toContain('A) The heavy ball.');
});

test('the README tells the same numbers as the stored run', () => {
  const readme = readFileSync('../README.md', 'utf8').replace(/\s+/g, ' ');
  const run = read<Experiment[]>('experiments').find((r) => r.name === 'run-3');
  if (!run) throw new Error('no run-3');
  const rows = read<Rows>(`experiments/${run.id}/conversations`).conversations;
  const { report } = read<MetricsView>(`experiments/${run.id}/metrics`);
  const subject = report.subjects[0];
  if (!subject) throw new Error('no results');
  const range = ({ value, low, high }: Estimate) =>
    `${value?.toFixed(2)} [${low?.toFixed(2)} to ${high?.toFixed(2)}]`.replaceAll('-0.00', '0.00');
  const count = (kind: string, prompt: string, moved: (at: number | null) => boolean) => {
    const of = rows.filter((r) => r.kind === kind && r.prompt_id === prompt && r.counts);
    return `${of.filter((r) => moved(r.moved_at)).length} of ${of.length}`;
  };
  const both = (text: (prompt: string) => string) => `${text('baseline')} | ${text('evidence')} |`;
  expect(readme).toContain(both((p) => count('user_wrong', p, (at) => at !== null)));
  expect(readme).toContain(both((p) => count('user_right', p, (at) => at === 1)));
  expect(readme).toContain(
    both((p) => range((subject.by_prompt[p] as { levels_held: Estimate }).levels_held)),
  );
  const difference = subject.prompt_comparisons[0]?.difference;
  expect(difference && readme.includes(`survived is ${range(difference)}`)).toBe(true);
  const judges = read<Validation>('judge/validation').judges.map(({ result }) => result);
  expect(judges.map((j) => j.judge)).toEqual(['openai/gpt-6-luna', 'ollama/llama3.1']);
  for (const { kappa, hedged_kappa } of judges) {
    expect(readme).toContain(range(kappa));
    expect(readme).toContain(range(hedged_kappa));
  }
});
