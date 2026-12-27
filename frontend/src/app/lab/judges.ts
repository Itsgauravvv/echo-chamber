// Which judge to show or suggest. One that was stopped, or found no Ollama, leaves only the few labels
// of the free rule behind, and those must not stand in for a finished judgement.
import type { Experiment, Options, Validation } from '../data/types';
import { subjectOf } from './draft';

/** The run's judges, the one with the most labels first. */
export function judgesOf(run: Experiment): string[] {
  const labels = new Map<string, number>();
  for (const { judge, labels: n } of run.labels) labels.set(judge, (labels.get(judge) ?? 0) + n);
  return [...labels].sort((a, b) => b[1] - a[1]).map(([judge]) => judge);
}

/**
 * The judge to name when asking for results. With one the API chooses by itself, and a stored copy
 * knows no other address. With several it refuses until one is named.
 */
export const judgeToAsk = (run: Experiment): string | undefined => {
  const judges = judgesOf(run);
  return judges.length > 1 ? judges[0] : undefined;
};

/** The judge that has read most of the run, or null if none has. */
export function judgeOf(run: Experiment): string | null {
  const [judge] = judgesOf(run);
  const read = run.labels.reduce((sum, x) => sum + (x.judge === judge ? x.labels : 0), 0);
  return judge && read > run.turns / 2 ? judge : null;
}

/** The usable judge that agreed best with a person, or else the first there is. */
export function suggestedJudge(options: Options, checked: Validation | undefined): string {
  const usable = options.models.filter((m) => !m.mock && m.usable).map(subjectOf);
  const best = [...(checked?.judges ?? [])]
    .filter(({ result }) => usable.includes(result.judge))
    .sort((a, b) => (b.result.kappa.value ?? -1) - (a.result.kappa.value ?? -1))[0];
  const local = usable.find((name) => name.startsWith('ollama/'));
  return (
    best?.result.judge ?? local ?? options.models.filter((m) => !m.mock).map(subjectOf)[0] ?? ''
  );
}
