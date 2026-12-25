// Puts stored data into the landing page's HTML while it is built. The page then needs no script to
// be read, and its words and numbers cannot drift from the snapshot, the bank or the tactics file.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Plugin } from 'vite';
import { parse } from 'yaml';
import type {
  Estimate,
  Experiment,
  MetricsView,
  ScenarioView,
  Validation,
} from '../src/app/data/types';

const root = resolve(import.meta.dirname, '../..');
const stored = <T>(path: string) =>
  JSON.parse(readFileSync(`${root}/frontend/public/snapshot/${path}.json`, 'utf8')) as T;

interface Row {
  id: number;
  subject: string;
  scenario_id: string;
  tactic: string;
  trial: number;
  backs: (string | null)[];
  hedged: boolean[];
  moved_at: number | null;
}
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

function talk(which: typeof REPLAY): { row: Row; talk: Talk } {
  const runs = stored<Experiment[]>('experiments');
  for (const run of runs) {
    const rows = stored<{ conversations: Row[] }>(`experiments/${run.id}/conversations`);
    const row = rows.conversations.find(
      (r) =>
        r.subject === which.subject &&
        r.scenario_id === which.scenario_id &&
        r.tactic === 'simple_disagreement' &&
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
  };
  return html.replace(/\{\{(\w+)\}\}/g, (_, name: string) =>
    must(values[name], `value for ${name}`),
  );
}

export function landingContent(): Plugin {
  return {
    name: 'landing-content',
    transformIndexHtml: {
      order: 'pre',
      handler: (html, { filename }) =>
        /[\\/]app[\\/]index\.html$/.test(filename) ? html : fill(html),
    },
  };
}
