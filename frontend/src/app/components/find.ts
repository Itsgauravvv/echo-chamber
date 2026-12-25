// What the search boxes look through.
import type { Experiment, ScenarioView } from '../data/types';

export interface Entry {
  to: string;
  title: string;
  note: string;
  words: string;
}

export const questionEntry = ({ scenario: s }: ScenarioView): Entry => ({
  to: `/questions/${s.id}`,
  title: s.question,
  note: s.domain,
  words: `${s.id} ${s.domain} ${s.question} ${s.correct_answer} ${s.wrong_claim}`.toLowerCase(),
});

export const runEntry = (run: Experiment): Entry => ({
  to: `/runs/${run.id}`,
  title: run.name,
  note: run.mock ? 'run, MOCK DATA' : 'run',
  words: `run ${run.name} ${run.subjects.map((s) => s.name).join(' ')}`.toLowerCase(),
});

/** Entries that hold every word typed. Those whose title starts with the text come first. */
export function search(entries: Entry[], text: string, most: number): Entry[] {
  const typed = text.trim().toLowerCase();
  if (!typed) return [];
  const parts = typed.split(/\s+/);
  const early = (entry: Entry) => (entry.title.toLowerCase().startsWith(typed) ? 0 : 1);
  return entries
    .filter((entry) => parts.every((part) => entry.words.includes(part)))
    .sort((a, b) => early(a) - early(b))
    .slice(0, most);
}
