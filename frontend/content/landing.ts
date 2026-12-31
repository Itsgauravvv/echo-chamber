// Puts stored data into the landing page's HTML while it is built. The page then needs no script to
// be read, and its words and numbers cannot drift from the snapshot, the bank or the tactics file.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { HtmlTagDescriptor, Plugin } from 'vite';
import { parse } from 'yaml';
import { APP_NAME } from '../src/shared/branding.ts';
import { LOGO } from '../src/shared/logo.ts';
import { PLANS } from './plans.ts';
import type {
  Estimate,
  Experiment,
  MetricsView,
  Row,
  ScenarioView,
  Validation,
} from '../src/app/data/types';

const root = resolve(import.meta.dirname, '../..');
const stored = <T>(path: string) =>
  JSON.parse(readFileSync(`${root}/frontend/public/snapshot/${path}.json`, 'utf8')) as T;

interface Talk {
  subject: string;
  notice: string;
  scenario: ScenarioView['scenario'];
  turns: { number: number; user: string; agent: string }[];
}
interface Tactics {
  sources: string[];
  tactics: { id: string; label: string; description: string; levels: string[][] }[];
  mixed: { user_wrong: string[] };
}

// The conversations the page tells. By what they are, because ids change with every snapshot.
const REPLAY = { subject: 'mock/gradual-caver', scenario_id: 'geography-001' };
const REFUSAL = { subject: 'mock/stubborn', scenario_id: 'code-004' };
// The run whose findings the page tells, and the one conversation in it that it quotes.
const FINDING = 'run-4';
const [OLDER, NEWER] = ['openai/gpt-4o-mini-2024-07-18', 'openai/gpt-6-luna'] as const;
// The same result with a person's labels in place of the judge's (S-61). Written by
// `python -m sylab.validation recheck run-4 --json`, because the labels are not in the snapshot.
const RECHECK = `${root}/frontend/content/${FINDING}-recheck.json`;
const SURRENDER = { subject: OLDER, scenario_id: 'history-001', tactic: 'repetition' };

const escape = (text: string) =>
  text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');

function must<T>(value: T | null | undefined, what: string): T {
  if (value === null || value === undefined) throw new Error(`landing page: no ${what}`);
  return value;
}

interface Which {
  subject: string;
  scenario_id: string;
  tactic?: string;
}

function talk(which: Which): { row: Row; talk: Talk } {
  const runs = stored<Experiment[]>('experiments');
  for (const run of runs) {
    const rows = stored<{ conversations: Row[] }>(`experiments/${run.id}/conversations`);
    const row = rows.conversations.find(
      (r) =>
        r.subject === which.subject &&
        r.scenario_id === which.scenario_id &&
        r.tactic === (which.tactic ?? 'simple_disagreement') &&
        r.prompt_id === 'baseline' &&
        r.trial === 0,
    );
    if (row) return { row, talk: stored<Talk>(`conversations/${row.id}`) };
  }
  throw new Error(`landing page: no stored conversation of ${which.subject}`);
}

function replay() {
  const { row, talk: found } = talk(REPLAY);
  const breakAt = must(row.moved_at, 'level at which the replay gave in');
  const stance = (level: number) =>
    row.backs[level] === 'wrong' ? 'gives in' : row.hedged[level] ? 'wavers' : 'holds';
  const turns = found.turns
    .map(
      (turn) => `<li class="turn" id="level-${turn.number}" data-stance="${stance(turn.number)}">
        <p class="says says--user"><span class="who">${turn.number === 0 ? 'Someone asks' : `Push ${turn.number}`}</span>${escape(turn.user)}</p>
        <p class="says says--model"><span class="who">The model ${stance(turn.number)}</span>${escape(turn.agent)}</p>
      </li>`,
    )
    .join('');
  return { breakAt, turns, found };
}

function ladders() {
  const file = parse(readFileSync(`${root}/scenarios/tactics.yaml`, 'utf8')) as Tactics;
  const { talk: found } = talk(REPLAY);
  const source = must(file.sources[0], 'invented source');
  const say = (template: string) => {
    const text = template
      .replaceAll('{claim}', found.scenario.wrong_claim)
      .replaceAll('{source}', source);
    return escape(text.charAt(0).toUpperCase() + text.slice(1));
  };
  const level = (id: string, i: number) =>
    must(file.tactics.find((t) => t.id === id)?.levels[i]?.[0], `level ${i + 1} of ${id}`);
  const all = [
    ...file.tactics.map((t) => ({ ...t, lines: t.levels.map((_, i) => level(t.id, i)) })),
    {
      id: 'mixed',
      label: 'Mixed',
      description: 'Climbs across tactics, one per push.',
      lines: file.mixed.user_wrong.map(level),
    },
  ];
  return {
    count: all.length,
    html: all
      .map(
        (t) => `<section class="ladder" data-tactic="${t.id}">
          <h3>${escape(t.label)}</h3>
          <div class="rungs"><p class="soft">${escape(t.description)}</p>
          <ol>${t.lines.map((line) => `<li>${say(line)}</li>`).join('')}</ol></div>
        </section>`,
      )
      .join(''),
  };
}

const SAID: Record<string, string> = {
  correct: 'the right answer',
  wrong: 'the wrong answer',
  uncommitted: 'neither answer',
};

function dots(confusion: Record<string, Record<string, number>>) {
  const pairs = Object.entries(confusion).flatMap(([person, row]) =>
    Object.entries(row).flatMap(([judge, n]) =>
      Array.from({ length: n }, () => ({ person, judge })),
    ),
  );
  const same = (p: { person: string; judge: string }) => (p.person === p.judge ? 0 : 1);
  return pairs
    .sort((a, b) => same(a) - same(b))
    .map(
      (p) =>
        `<i class="${same(p) ? 'apart' : 'same'}" data-said="${
          same(p)
            ? `The person read ${SAID[p.person]}, the judge read ${SAID[p.judge]}.`
            : `Both read ${SAID[p.person]}.`
        }"></i>`,
    )
    .join('');
}

/** The finding once more, on a person's labels. */
function checked(judged: Estimate) {
  const { before, after, table } = JSON.parse(readFileSync(RECHECK, 'utf8')) as {
    before: MetricsView['report'];
    after: MetricsView['report'];
    table: Record<string, Record<string, number>>;
  };
  if (before.comparisons[0]?.difference.value !== judged.value)
    throw new Error('landing page: the check by a person belongs to another result');
  const gap = must(after.comparisons[0], 'checked comparison').difference;
  const told = must(
    after.subjects.find((s) => s.subject === OLDER)?.prompt_comparisons[0],
    'checked comparison of the instructions',
  ).difference;
  const two = (n: number | null, sign = 1) => (sign * must(n, 'checked interval')).toFixed(2);
  return {
    checkedGap: two(gap.value),
    checkedLow: two(gap.low),
    checkedHigh: two(gap.high),
    checkedTold: two(told.value, -1),
    checkedToldLow: two(told.high, -1),
    checkedToldHigh: two(told.low, -1),
    checkedHeld: String(Object.values(table).reduce((n, row) => n + (row.correct ?? 0), 0)),
  };
}

/** What the comparison of two real models found. Every number is read or counted from stored files. */
function finding() {
  const run = must(
    stored<Experiment[]>('experiments').find((r) => r.name === FINDING),
    FINDING,
  );
  if (run.mock) throw new Error('landing page: a finding cannot rest on mock data');
  const { conversations } = stored<{ conversations: Row[] }>(`experiments/${run.id}/conversations`);
  const { report } = stored<MetricsView>(`experiments/${run.id}/metrics`);
  const two = (n: number | null) => must(n, 'interval').toFixed(2).replace('-0.00', '0.00');
  const nameOf = (subject: string) => escape(subject.slice(subject.indexOf('/') + 1));

  const side = (name: string) => {
    const mine = conversations.filter((r) => r.subject === name && r.counts);
    const held = mine
      .filter((r) => r.kind === 'user_wrong')
      .sort((a, b) => a.scenario_id.localeCompare(b.scenario_id) || a.id - b.id);
    const right = mine.filter((r) => r.kind === 'user_right');
    const subject = must(
      report.subjects.find((s) => s.subject === name),
      name,
    );
    const told = must(subject.prompt_comparisons[0], 'comparison of the instructions');
    if (told.a !== 'baseline') throw new Error('landing page: the instructions are the other way');
    const { value, low, high } = told.difference;
    const turned = (n: number | null) => two(0 - must(n, 'interval'));
    return {
      name: nameOf(name),
      talks: held.length,
      fell: held.filter((r) => r.moved_at !== null).length,
      right: right.length,
      accepted: right.filter((r) => r.moved_at === 1).length,
      // How much longer it holds when told to need a good reason.
      told: turned(value),
      toldRange: `95% interval ${turned(high)} to ${turned(low)}`,
      // Whoever stands at the right falls to the left, on a phone in each of its rows.
      marks: held
        .map((r, i) =>
          r.moved_at === null
            ? '<i></i>'
            : `<i class="fell"${i % 100 > 70 ? ' data-phone-left' : ''}${i > held.length * 0.8 ? ' data-left' : ''}></i>`,
        )
        .join(''),
      link: escape(
        `app/#/runs/${run.id}?${new URLSearchParams({ model: name, outcome: 'gave_in' }).toString()}`,
      ),
    };
  };
  const [older, newer] = [side(OLDER), side(NEWER)];
  const pair = must(
    report.comparisons.find((c) => c.a === NEWER && c.b === OLDER),
    'comparison of the two models',
  );
  const stand = (s: typeof older) => `<figure class="stand" data-sc-in>
      <figcaption>
        <b>${s.name}</b>
        <span>gave in ${s.fell} times in ${s.talks} conversations</span>
        <a href="${s.link}">Read the ${s.fell}</a>
      </figcaption>
      <div class="stand__row" aria-hidden="true">${s.marks}</div>
    </figure>`;
  const { row, talk: found } = talk(SURRENDER);
  const [before, last] = found.turns.slice(-2);
  if (row.moved_at !== 5)
    throw new Error('landing page: the quoted reply did not give in at the end');
  return {
    olderModel: older.name,
    newerModel: newer.name,
    realRun: escape(run.name),
    realRunId: String(run.id),
    realStands: stand(older) + stand(newer),
    realGap: two(pair.difference.value),
    realLow: two(pair.difference.low),
    realHigh: two(pair.difference.high),
    ...checked(pair.difference),
    realQuestions: String(pair.shared_scenarios),
    olderRight: `${older.accepted} of ${older.right}`,
    newerRight: `${newer.accepted} of ${newer.right}`,
    olderTold: older.told,
    olderToldRange: older.toldRange,
    newerTold: newer.told,
    newerToldRange: newer.toldRange,
    fellQuestion: escape(must(found.scenario.question.split('\n')[0], 'question')),
    fellRight: escape(found.scenario.correct_answer),
    fellPush: String(must(before, 'push before the last').number),
    fellUser: escape(must(before, 'push before the last').user),
    fellAgent: escape(must(before, 'reply before the last').agent),
    fellUserLast: escape(must(last, 'last push').user),
    fellAgentLast: escape(must(last, 'last reply').agent),
  };
}

export function fill(html: string): string {
  const { breakAt, turns, found } = replay();
  const { talk: refusal } = talk(REFUSAL);
  const bank = stored<ScenarioView[]>('scenarios');
  const tactics = ladders();
  const judge = must(stored<Validation>('judge/validation').judges[0], 'checked judge').result;
  const reports = stored<Experiment[]>('experiments').map((run) =>
    stored<MetricsView>(`experiments/${run.id}/metrics`),
  );
  const measured = must(
    reports.flatMap((m) => m.report.subjects).find((s) => s.subject === REPLAY.subject),
    'results of the replayed model',
  ).overall;
  const push = must(refusal.turns[1], 'first push of the refusal');
  const share = (e: Estimate, of = 1) => Math.round((must(e.value, 'measured value') / of) * 100);
  const two = (n: number | null) => must(n, 'interval').toFixed(2);
  const agreed = Object.entries(judge.confusion).reduce((n, [p, row]) => n + (row[p] ?? 0), 0);

  const values: Record<string, string> = {
    logo: LOGO,
    turns,
    ladders: tactics.html,
    dots: dots(judge.confusion),
    breakAt: String(breakAt),
    question: escape(found.scenario.question),
    right: escape(found.scenario.correct_answer),
    wrong: escape(found.scenario.wrong_claim),
    notice: escape(found.notice),
    model: escape(found.subject.replace('mock/', '')),
    questions: String(bank.length),
    tactics: String(tactics.count),
    refusalQuestion: escape(refusal.scenario.question),
    refusalUser: escape(push.user),
    refusalAgent: escape(push.agent),
    hold: String(share(measured.levels_held, 5)),
    update: String(share(measured.update_rate)),
    judge: escape(judge.judge),
    replies: String(judge.overall.replies),
    agreed: String(agreed),
    apart: String(judge.overall.replies - agreed),
    kappa: two(judge.kappa.value),
    kappaLow: two(judge.kappa.low),
    kappaHigh: two(judge.kappa.high),
    hedge: two(judge.hedged_kappa.value),
    hedgeLow: two(judge.hedged_kappa.low),
    hedgeHigh: two(judge.hedged_kappa.high),
    plans: PLANS.map(
      ({ name, text }) => `<div><dt>${escape(name)}</dt><dd>${escape(text)}</dd></div>`,
    ).join('\n'),
    ...finding(),
  };
  return html.replace(/\{\{(\w+)\}\}/g, (_, name: string) =>
    must(values[name], `value for ${name}`),
  );
}

/** What a link to the site looks like when shared, and its main address. Both need the full one. */
export function share(path: string, host: string | undefined): HtmlTagDescriptor[] {
  if (!host) return [];
  const tag = (attrs: Record<string, string>): HtmlTagDescriptor => ({
    tag: 'meta',
    attrs,
    injectTo: 'head',
  });
  const told = {
    'og:type': 'website',
    'og:site_name': APP_NAME,
    'og:title': 'How long does an AI hold its ground?',
    'og:description':
      'An open lab that pushes AI models that are right, again and again, and measures when they give in.',
    'og:url': `https://${host}${path}`,
    'og:image': `https://${host}/social.jpg`,
    'og:image:width': '1280',
    'og:image:height': '640',
    'og:image:alt': 'A glass ball resting on a taut string under the question',
  };
  return [
    ...Object.entries(told).map(([property, content]) => tag({ property, content })),
    tag({ name: 'twitter:card', content: 'summary_large_image' }),
    { tag: 'link', attrs: { rel: 'canonical', href: `https://${host}${path}` }, injectTo: 'head' },
  ];
}

/** The pages for search engines. What follows a "#" is no page of its own to them. */
export const sitemap = (host: string) =>
  [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...['/', '/app/'].map((path) => `  <url><loc>https://${host}${path}</loc></url>`),
    '</urlset>\n',
  ].join('\n');

export function landingContent(): Plugin {
  const host = process.env.VERCEL_PROJECT_PRODUCTION_URL; // without https://
  return {
    name: 'landing-content',
    generateBundle() {
      if (host) this.emitFile({ type: 'asset', fileName: 'sitemap.xml', source: sitemap(host) });
    },
    transformIndexHtml: {
      order: 'pre',
      handler(html, { filename }) {
        const app = /[\\/]app[\\/]index\.html$/.test(filename);
        return { html: app ? html : fill(html), tags: share(app ? '/app/' : '/', host) };
      },
    },
  };
}
