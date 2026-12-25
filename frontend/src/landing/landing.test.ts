import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { fill } from '../../content/landing.ts';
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
