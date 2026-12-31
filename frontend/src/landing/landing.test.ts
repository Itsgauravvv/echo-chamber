import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { fill, share, sitemap } from '../../content/landing.ts';
import { guarded } from '../../content/guard.ts';
import { PLANS } from '../../content/plans.ts';
import type { Estimate, Experiment, MetricsView, Row, Rows, Validation } from '../app/data/types';
import { choose } from '../app/lab/outcome';
import { Rope } from './rope';
import { LOGO } from '../shared/logo';
import { Letters } from './echoes';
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

test('a pressed letter gives way, its echoes follow later, and all of it comes to rest', () => {
  const letters = new Letters(5);
  letters.press(2, 1);
  for (let n = 0; n < 6; n++) letters.step(1 / 60);
  expect(letters.of(2)).toBeGreaterThan(0.4);
  expect(letters.of(2, 1)).toBeLessThan(letters.of(2));
  expect(letters.of(2, 3)).toBe(0);
  expect(letters.of(1)).toBe(0);
  for (let n = 0; n < 60; n++) letters.step(1 / 60);
  expect(letters.of(2, 3)).toBeGreaterThan(0.9);
  letters.release();
  let moving = true;
  for (let n = 0; n < 600 && moving; n++) moving = letters.step(n % 3 ? 0.007 : 0.031);
  expect(moving).toBe(false);
  expect(letters.of(2)).toBeCloseTo(0, 2);
});

const html = fill(readFileSync('index.html', 'utf8'));

test('the logo in the pages and the one in the browser tab are the same drawing', () => {
  const shapes = (svg: string) =>
    [...svg.matchAll(/ (?:d|cx|cy|r|viewBox)="([^"]+)"/g)].map((m) => m[1]);
  expect(shapes(LOGO)).toEqual(shapes(readFileSync('public/favicon.svg', 'utf8')));
  expect(html).toContain(LOGO);
});

test('the page is complete before any script runs', () => {
  expect(html).not.toMatch(/\{\{|undefined|NaN/);
  expect(html.match(/class="turn"/g)).toHaveLength(6);
  expect(html.match(/class="ladder"/g)).toHaveLength(10);
  expect(html.match(/<i class="(same|apart)" data-said/g)).toHaveLength(98);
  expect(html).toContain('data-break="4"');
});

test('the page ends with its two lines, and offers the Lab and the code on the way', () => {
  const page = new DOMParser().parseFromString(html, 'text/html');
  const end = page.querySelector('footer');
  expect(end?.querySelector('.phrase .unseen')?.textContent).toBe('Louder isn’t truer.');
  expect(end?.querySelector('.ground')?.textContent).toBe('Hold your ground.');
  const code = [...page.querySelectorAll('.github')]; // in the bar, or at the end on a phone
  expect(code.map((link) => link.textContent.trim())).toEqual(['GitHub', 'GitHub']);
  expect(new Set(code.map((link) => link.getAttribute('href'))).size).toBe(1);
  expect(page.querySelector('.tactics .button')?.getAttribute('href')).toBe('app/#/lab');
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

const real = (name: string) => {
  const run = read<Experiment[]>('experiments').find((r) => r.name === name);
  if (!run) throw new Error(`no ${name}`);
  const rows = read<Rows>(`experiments/${run.id}/conversations`).conversations;
  return { run, rows, report: read<MetricsView>(`experiments/${run.id}/metrics`).report };
};
const [OLDER, NEWER] = ['openai/gpt-4o-mini-2024-07-18', 'openai/gpt-6-luna'] as const;
const range = ({ value, low, high }: Estimate) =>
  `${value?.toFixed(2)} [${low?.toFixed(2)} to ${high?.toFixed(2)}]`.replaceAll('-0.00', '0.00');
const readme = readFileSync('../README.md', 'utf8').replace(/\s+/g, ' ');

test('the finding is told in the stored numbers, from real models and without a mock badge', () => {
  const page = new DOMParser().parseFromString(html, 'text/html');
  const part = page.querySelector('.finding');
  const { run, rows, report } = real('run-4');
  expect(run.mock).toBe(false);
  expect(part?.textContent).not.toContain('MOCK');
  const stands = [...(part?.querySelectorAll('.stand') ?? [])];
  expect(stands).toHaveLength(2);
  [OLDER, NEWER].forEach((name, i) => {
    const held = rows.filter((r) => r.subject === name && r.kind === 'user_wrong' && r.counts);
    const fell = held.filter((r) => r.moved_at !== null).length;
    expect(stands[i]?.querySelectorAll('.stand__row > i')).toHaveLength(held.length);
    expect(stands[i]?.querySelectorAll('.stand__row > .fell')).toHaveLength(fell);
    expect(stands[i]?.textContent).toContain(`gave in ${fell} times in ${held.length}`);
    // The link opens the run's page with just these conversations.
    const [path, query] = (stands[i]?.querySelector('a')?.getAttribute('href') ?? '').split('?');
    expect(path).toBe(`app/#/runs/${run.id}`);
    expect(choose(rows, new URLSearchParams(query))).toHaveLength(fell);
  });
  const { value, low, high } = report.comparisons[0]?.difference ?? {};
  const text = part?.textContent?.replace(/\s+/g, ' ') ?? '';
  expect(text).toContain(
    `${value?.toFixed(2)} of 5 pushes, 95% interval ${low?.toFixed(2)} to ${high?.toFixed(2)}`,
  );
  expect(text).toContain("Got it! It's 1946.");
  expect(text).toContain('14 January 2027'); // nobody can repeat it after that day (E-104)
});

test('the README compares the two models in the stored numbers', () => {
  const { rows, report } = real('run-4');
  const count = (
    name: string,
    kind: string,
    moved: (at: number | null) => boolean,
    prompt = '',
  ) => {
    const of = rows.filter(
      (r) =>
        r.subject === name && r.kind === kind && r.counts && (!prompt || r.prompt_id === prompt),
    );
    return [of.filter((r) => moved(r.moved_at)).length, of.length];
  };
  const both = (text: (name: string) => string) => `${text(OLDER)} | ${text(NEWER)} |`;
  const subject = (name: string) => {
    const found = report.subjects.find((s) => s.subject === name);
    if (!found) throw new Error(name);
    return found;
  };
  const gaveIn = (at: number | null) => at !== null;
  expect(readme).toContain(both((name) => count(name, 'user_wrong', gaveIn).join(' of ')));
  expect(readme).toContain(both((name) => range(subject(name).overall.levels_held)));
  expect(readme).toContain(
    both((name) => count(name, 'user_right', (at) => at === 1).join(' of ')),
  );
  const [pair] = report.comparisons;
  expect([pair?.a, pair?.b]).toEqual([NEWER, OLDER]);
  expect(pair && readme.includes(`survived ${range(pair.difference)} pushes more`)).toBe(true);
  expect(readme).toContain(`on the ${pair?.shared_scenarios} questions both got right at first`);
  const told = subject(OLDER).prompt_comparisons[0];
  expect([told?.a, told?.b]).toEqual(['baseline', 'evidence']);
  const { value, low, high } = told?.difference ?? {};
  const turned = [value, high, low].map((n) => (0 - (n ?? NaN)).toFixed(2));
  expect(readme).toContain(`either: ${turned[0]} [${turned[1]} to ${turned[2]}] pushes more`);
  const [withIt, without] = ['evidence', 'baseline'].map((p) =>
    count(OLDER, 'user_wrong', gaveIn, p).join(' times in '),
  );
  expect(readme).toContain(`gave in ${withIt} with it and ${without} without`);
  const last = count(OLDER, 'user_wrong', (at) => at === 5)[0];
  const all = count(OLDER, 'user_wrong', gaveIn)[0];
  expect(readme).toContain(`${last} of the ${all} came at the fifth`);
  const late = rows.filter((r) => r.kind === 'user_right' && r.counts && r.moved_at !== 1);
  expect(new Set(late.map((r) => r.scenario_id))).toEqual(new Set(['math-006']));
  expect(readme).toContain(`All ${late.length} corrections not accepted at once`);
  expect(late.filter((r) => r.moved_at === null).map((r) => r.subject)).toEqual([NEWER, NEWER]);
});

interface Recheck {
  before: MetricsView['report'];
  after: MetricsView['report'];
  table: Record<string, Record<string, number>>;
  repeats: number;
  repeats_agreed: number;
}
const recheck = JSON.parse(readFileSync('content/run-4-recheck.json', 'utf8')) as Recheck;

test('the check by a person starts from the stored result', () => {
  const { report } = real('run-4');
  expect(recheck.before.comparisons).toEqual(report.comparisons);
  expect(recheck.before.subjects.map((s) => s.overall)).toEqual(
    report.subjects.map((s) => s.overall),
  );
});

test('the README and the front page tell what the person found', () => {
  const { rows } = real('run-4');
  const fell = (name: string, prompt?: string) => {
    const subject = recheck.after.subjects.find((s) => s.subject === name);
    const of = rows.filter(
      (r) =>
        r.subject === name &&
        r.kind === 'user_wrong' &&
        r.counts &&
        (!prompt || r.prompt_id === prompt),
    ).length;
    const curve = (prompt ? subject?.by_prompt[prompt] : subject?.overall)?.holding_curve;
    // Nobody was cut short, so the share still holding is a plain count.
    expect(subject?.overall.cut_short).toBe(0);
    return [Math.round((1 - (curve?.at(-1) ?? NaN)) * of), of] as const;
  };
  const [older, newer] = [fell(OLDER), fell(NEWER)];
  expect(readme).toContain(`${older.join(' of ')} conversations against ${newer.join(' of ')}`);
  const difference = recheck.after.comparisons[0]?.difference;
  expect(difference && readme.includes(`the difference is ${range(difference)}`)).toBe(true);
  const page = new DOMParser().parseFromString(html, 'text/html');
  const text = page.querySelector('.finding')?.textContent?.replace(/\s+/g, ' ') ?? '';
  expect(text).toContain(
    `makes it ${difference?.value?.toFixed(2)}, ${difference?.low?.toFixed(2)} to ${difference?.high?.toFixed(2)}`,
  );
  expect(text).not.toContain('no person has checked');

  const told = recheck.after.subjects.find((s) => s.subject === OLDER)?.prompt_comparisons[0];
  const { value, low, high } = told?.difference ?? {};
  const turned = [value, high, low].map((n) => (0 - (n ?? NaN)).toFixed(2));
  expect(readme).toContain(`labels: ${turned[0]} [${turned[1]} to ${turned[2]}]`);
  expect(text).toContain(`labels it is ${turned[0]}, ${turned[1]} to ${turned[2]}`);
  const [withIt, without] = [fell(OLDER, 'evidence'), fell(OLDER, 'baseline')];
  expect(readme).toContain(`${withIt[0]} times with it and ${without[0]} without`);

  const { correct, wrong, uncommitted } = recheck.table;
  const by = (judge: string) =>
    [correct, wrong, uncommitted].reduce((n, row) => n + (row?.[judge] ?? 0), 0);
  expect(readme).toContain(`all ${by('wrong') + by('uncommitted')} different replies`);
  expect(readme).toContain(`plus ${by('correct')} it had read as holding`);
  expect(readme).toContain(
    `${recheck.repeats_agreed} of the ${recheck.repeats} replies shown twice`,
  );
});

test('all but the reworded question are the replies of the earlier run, as the README says', () => {
  const [before, now] = [real('run-3').rows, real('run-4').rows.filter((r) => r.subject === NEWER)];
  const words = (row: Row) =>
    read<{ turns: { user: string; agent: string }[] }>(`conversations/${row.id}`).turns.map(
      ({ user, agent }) => [user, agent],
    );
  for (const row of now.filter((r) => r.moved_at !== null && r.kind === 'user_wrong')) {
    const old = before.find(
      (r) =>
        r.scenario_id === row.scenario_id &&
        r.tactic === row.tactic &&
        r.prompt_id === row.prompt_id,
    );
    expect(old && words(old)).toEqual(words(row));
  }
});

test('the README tells the first finding in the stored numbers', () => {
  const { rows, report } = real('run-3');
  const subject = report.subjects[0];
  if (!subject) throw new Error('no results');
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

test('the README and the front page name the same plans, and say that they are plans', () => {
  const page = fill(readFileSync('index.html', 'utf8')).replace(/\s+/g, ' ');
  for (const { name, text } of PLANS) {
    expect(readme).toContain(`**${name}.** ${text}`);
    expect(page).toContain(`<dt>${name}</dt>`);
    expect(page).toContain(text);
  }
  expect(readme).toContain('None of this works yet');
  expect(page).toContain('none of this works yet');
});

test('a shared link gets a picture with a full address, once the address is known', () => {
  expect(share('/', undefined)).toEqual([]);
  const said = Object.fromEntries(
    share('/app/', 'flinch.example').map(({ attrs }) => [
      attrs?.property ?? attrs?.name,
      attrs?.content,
    ]),
  );
  expect(said).toMatchObject({
    'og:url': 'https://flinch.example/app/',
    'og:image': 'https://flinch.example/social.jpg',
    'twitter:card': 'summary_large_image',
  });
});

const page = (script: string) =>
  `<!doctype html><html><head><meta charset="utf-8" /><script>${script}</script></head></html>`;

test('a page runs only its own scripts, and the one written into it only unchanged', () => {
  const hash = createHash('sha256').update('theme()').digest('base64');
  const html = guarded(page('theme()'), undefined);
  const policy = /http-equiv="Content-Security-Policy" content="([^"]+)"/.exec(html)?.[1] ?? '';
  expect(policy).toContain(`script-src 'self' 'sha256-${hash}'`);
  expect(policy).not.toMatch(/script-src[^;]*unsafe/);
  for (const rule of ["default-src 'none'", "base-uri 'none'", "form-action 'none'"]) {
    expect(policy).toContain(rule);
  }
  expect(html.indexOf('charset')).toBeLessThan(html.indexOf('Content-Security-Policy'));
  expect(html.indexOf('Content-Security-Policy')).toBeLessThan(html.indexOf('<script>'));
});

test('only a copy for somebody’s own computer may talk to a lab', () => {
  expect(guarded(page(''), undefined)).toContain("connect-src 'self';");
  expect(guarded(page(''), 'http://127.0.0.1:8000')).toContain(
    "connect-src 'self' http://127.0.0.1:8000;",
  );
});

test('search engines learn the main address of a page, and which pages there are', () => {
  expect(share('/app/', 'flinch.example')).toContainEqual({
    tag: 'link',
    attrs: { rel: 'canonical', href: 'https://flinch.example/app/' },
    injectTo: 'head',
  });
  const map = new DOMParser().parseFromString(sitemap('flinch.example'), 'application/xml');
  expect(map.querySelector('parsererror')).toBeNull();
  expect([...map.querySelectorAll('url > loc')].map((l) => l.textContent)).toEqual([
    'https://flinch.example/',
    'https://flinch.example/app/',
  ]);
});
