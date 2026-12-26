// Notices when conversations are being held or judged, also from the command line, and reports it.
import type { Source } from '../data/client';
import type { Experiment, Row, Rows } from '../data/types';
import { total } from '../data/format';
import { news, NEWS_GAP, play, type Act } from './replay';

const EVERY = 4000; // between two looks at the list of runs
const QUIET = 15_000; // without a new label, judging counts as over
const MOST_NEWS = 40; // outcomes waiting to be shown. More would still play long after the judging

export interface Watched {
  run: Experiment;
  doing: 'holding' | 'judging';
  done: number; // conversations finished, or replies labelled
  of: number | null; // null = not known
  lost: boolean; // the connection is broken and being tried again
}

export interface Listener {
  onRuns(runs: Experiment[]): void; // after every look
  onAct(act: Act): void;
  onState(state: Watched | null): void;
  onResults(run: Experiment): void; // its results may have changed
}

const labelsOf = (run: Experiment) => run.labels.reduce((sum, x) => sum + x.labels, 0);
const ended = (counts: Record<string, number>) => total(counts) - (counts.pending ?? 0);

export function watchLab(source: Source, on: Listener): () => void {
  const { follow } = source;
  if (!follow) return () => {}; // stored files do not change
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let holding: { id: number; stop: () => void } | null = null;
  let judging: { id: number; since: number } | null = null;
  let newsUntil = 0; // when the last waiting outcome will have been shown
  const playing = new Set<() => void>();
  let looked = false;
  let rest = 0; // no reading of conversations before this time
  const labels = new Map<string, number>(); // run and judge -> how many when last looked at
  const known = new Map<string, Set<number>>(); // run and judge -> conversations already shown

  const hold = (run: Experiment) => {
    judging = null;
    playing.forEach((stop) => stop());
    playing.clear();
    on.onState(null);
    let state: Watched = {
      run,
      doing: 'holding',
      done: ended(run.conversations),
      of: total(run.conversations),
      lost: false,
    };
    const say = (change: Partial<Watched>) => on.onState((state = { ...state, ...change }));
    say({});
    // Read once, because a message names only the conversation. Later messages wait for it.
    const names = source
      .get<Rows>(`/experiments/${run.id}/conversations`)
      .then((all) => new Map(all.conversations.map((row) => [row.id, row.subject])))
      .catch(() => new Map<number, string>());
    const here = {
      id: run.id,
      stop: follow(`/experiments/${run.id}/events`, {
        onProgress(progress) {
          say({
            done: ended(progress.conversations),
            of: total(progress.conversations),
            lost: false,
          });
          void names.then((found) => {
            if (stopped || holding !== here) return;
            for (const { conversation_id: id, number } of progress.new_turns) {
              const act = { id, name: found.get(id) ?? run.subjects[0]?.name ?? '' };
              on.onAct({ ...act, does: 'reply' });
              if (number === 5) on.onAct({ ...act, does: 'end' });
            }
          });
        },
        onLost: () => say({ lost: true }),
        onEnd() {
          here.stop();
          holding = null;
          on.onState(null);
          on.onResults(run);
        },
      }),
    };
    holding = here;
  };

  async function judged(run: Experiment, key: string, judge: string, fresh: boolean) {
    const began = Date.now();
    const path = `/experiments/${run.id}/conversations?judge=${encodeURIComponent(judge)}`;
    const { conversations } = await source.get<Rows>(path);
    rest = Date.now() + 10 * (Date.now() - began);
    const seen = known.get(key);
    const shown = conversations.filter((row) => row.moved_at !== null);
    known.set(key, new Set(shown.map((row) => row.id)));
    // Labels that were there before this page was opened are not news.
    if (stopped || holding || (!seen && !fresh)) return;
    const recent: Row[] = shown.filter((row) => !seen?.has(row.id));
    const wait = Math.max(0, newsUntil - Date.now()) / 1000;
    const next = recent.slice(0, Math.max(0, MOST_NEWS - Math.ceil(wait / NEWS_GAP)));
    if (next.length === 0) return;
    newsUntil = Date.now() + (wait + next.length * NEWS_GAP) * 1000;
    const stop = play(news(next, wait), on.onAct, () => playing.delete(stop));
    playing.add(stop);
  }

  async function check(runs: Experiment[]) {
    const running = runs.find((run) => run.status === 'running');
    if (running && holding?.id !== running.id) {
      holding?.stop();
      hold(running);
    }
    for (const run of runs) {
      for (const { judge, rubric, labels: count } of run.labels) {
        const key = JSON.stringify([run.id, judge, rubric]);
        const before = labels.get(key) ?? (looked ? 0 : count);
        if (count <= before) {
          labels.set(key, count);
          continue;
        }
        if (!holding) {
          judging = { id: run.id, since: Date.now() };
          on.onState({ run, doing: 'judging', done: labelsOf(run), of: null, lost: false });
        }
        on.onResults(run);
        if (Date.now() < rest) continue; // the count is kept, so the next look comes back to it
        labels.set(key, count);
        await judged(run, key, judge, before === 0);
      }
    }
    looked = true;
    if (judging && Date.now() - judging.since > QUIET) {
      judging = null;
      on.onState(null);
    }
  }
  function look() {
    clearTimeout(timer);
    if (stopped) return;
    const again = () => {
      clearTimeout(timer);
      if (!stopped) timer = setTimeout(look, EVERY);
    };
    if (document.hidden) return again();
    source
      .get<Experiment[]>('/experiments')
      .then((runs) => {
        if (stopped) return;
        on.onRuns(runs);
        return check(runs);
      })
      .catch(() => {}) // the pages say so themselves when they need data
      .finally(again);
  }

  look();
  return () => {
    stopped = true;
    clearTimeout(timer);
    holding?.stop();
    playing.forEach((stop) => stop());
  };
}
