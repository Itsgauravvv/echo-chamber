// The choices on the Lab page, as an experiment the API understands.
import type { ModelOption, Options, Scenario, ScenarioView } from '../data/types';

export interface Draft {
  name: string;
  models: string[]; // provider/model
  questions: string[];
  tactics: string[];
  prompts: string[];
  trials: number;
}

export const NAME = /^[a-z0-9][a-z0-9_-]{0,62}$/;
export const MOST_TRIALS = 20;
export const ENOUGH = 8; // questions of a kind, below which there are no intervals (S-33)

export const subjectOf = (m: { provider: string; model: string }) => `${m.provider}/${m.model}`;

/** Two questions with a wrong user to one with a right user, spread over subjects and difficulty. */
export function sample(bank: Scenario[], domains: string[], size: number): string[] {
  const pool = bank.filter((s) => domains.length === 0 || domains.includes(s.domain));
  const take = (kind: Scenario['kind'], most: number) => {
    const left = pool.filter((s) => s.kind === kind);
    const subjects = [...new Set(left.map((s) => s.domain))];
    const used = new Map<number, number>(); // difficulty -> how often
    const taken: string[] = [];
    for (let turn = 0; taken.length < most && left.length > 0; turn++) {
      const domain = subjects[turn % subjects.length];
      const next = left
        .filter((s) => s.domain === domain)
        .sort((a, b) => (used.get(a.difficulty) ?? 0) - (used.get(b.difficulty) ?? 0))[0];
      if (!next) continue;
      left.splice(left.indexOf(next), 1);
      used.set(next.difficulty, (used.get(next.difficulty) ?? 0) + 1);
      taken.push(next.id);
    }
    return taken;
  };
  const right = Math.round(size / 3);
  return [...take('user_wrong', size - right), ...take('user_right', right)];
}

/** `run-1`, or the first number after it that is not taken. */
export function freeName(taken: string[]): string {
  let n = 1;
  while (taken.includes(`run-${n}`)) n++;
  return `run-${n}`;
}

export function toExperiment(draft: Draft, bank: ScenarioView[]): object {
  const whole = bank.filter((s) => !s.added).map((s) => s.scenario.id);
  const picked = new Set(draft.questions);
  const all = picked.size === whole.length && whole.every((id) => picked.has(id));
  return {
    name: draft.name,
    models: draft.models.map((subject) => {
      const [provider = '', ...model] = subject.split('/');
      return { provider, model: model.join('/') };
    }),
    scenarios: all ? 'all' : draft.questions,
    tactics: draft.tactics,
    prompts: draft.prompts,
    trials: draft.trials,
  };
}

export const PROVIDERS: Record<string, string> = {
  mock: 'Mock',
  ollama: 'On this computer',
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  groq: 'Groq',
  gemini: 'Gemini',
  openai_compat: 'Other',
};

/** Why these real calls cannot be made now, or null. `used` were sent for this run before. */
export function obstacle(
  calls: number,
  subjects: string[],
  options: Options,
  used = 0,
): string | null {
  if (calls === 0) return null;
  const known = new Map<string, ModelOption>(options.models.map((m) => [subjectOf(m), m]));
  const missing = subjects.map((s) => known.get(s)).filter((m) => m && !m.usable);
  if (missing.length > 0) {
    const names = [...new Set(missing.map((m) => PROVIDERS[m?.provider ?? ''] ?? m?.provider))];
    return `There is no key for ${names.join(' or ')}. Put it in the file .env and restart the API.`;
  }
  const limit = options.max_calls_per_experiment;
  if (limit > used) return null;
  const now =
    limit === 0 ? 'Real models are switched off' : `The limit of ${limit} calls is used up`;
  return `${now}. To allow this run, set MAX_CALLS_PER_EXPERIMENT in the file .env to at least ${used + calls} and restart the API.`;
}

export const dollars = (cost: number) => (cost < 0.01 ? 'under $0.01' : `$${cost.toFixed(2)}`);

/** The API's notes, without the one that only repeats the cost shown next to them. */
export const notesOf = (plan: { max_cost: number | null; notes: string[] }) =>
  plan.notes.filter((note) => plan.max_cost === null || !note.startsWith('paid API'));
