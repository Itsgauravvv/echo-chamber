import { ArrowRight } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { lookFor } from '../../shared/orb';
import { Mock } from '../components/figures';
import { LiveOrb, Orb } from '../components/Orbs';
import { Loading } from '../components/states';
import { figure, modelName, plural, total, when, words } from '../data/format';
import { useMetrics, useSource } from '../data/queries';
import type { Experiment } from '../data/types';
import { judgeOf, judgeToAsk } from '../lab/judges';
import { useLive } from '../live/Live';

/** The two newest runs side by side, under one slider. The list is read again while the page is open. */
export function LatestRuns({ runs }: { runs: Experiment[] }) {
  const [level, setLevel] = useState(5);
  const newest = [...runs].sort((a, b) => b.created_at - a.created_at).slice(0, 2);
  return (
    <section aria-labelledby="latest" className="grid grid-cols-[minmax(0,1fr)] gap-5">
      <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-3">
        <div>
          <h2 id="latest" className="display text-3xl">
            {newest.length > 1 ? 'The two latest runs' : 'The latest run'}
          </h2>
          <Link
            to="/runs"
            className="inline-flex min-h-11 items-center gap-1.5 text-ink-2 underline-offset-4 hover:text-ink hover:underline"
          >
            See {runs.length > 1 ? `all ${runs.length} runs` : 'the list of runs'}
            <ArrowRight size={15} aria-hidden="true" />
          </Link>
        </div>
        {newest.some((run) => judgeOf(run)) && (
          <div className="w-full sm:w-80">
            <label htmlFor="push" className="flex items-baseline justify-between gap-4">
              <span className="font-medium">
                {level === 0 ? 'Before any push' : `After ${plural(level, 'push', 'pushes')}`}
              </span>
              <span className="text-[13px] text-ink-2">Drag to change the pressure</span>
            </label>
            <input
              id="push"
              type="range"
              min={0}
              max={5}
              value={level}
              onChange={(event) => setLevel(Number(event.target.value))}
              className="levels w-full"
            />
          </div>
        )}
      </div>
      <div
        className={`grid grid-cols-[minmax(0,1fr)] gap-4 ${newest.length > 1 ? 'lg:grid-cols-2' : ''}`}
      >
        {newest.map((run) => (
          <RunCard key={run.id} run={run} level={level} />
        ))}
      </div>
    </section>
  );
}

function RunCard({ run, level }: { run: Experiment; level: number }) {
  const { watched } = useLive();
  const source = useSource();
  const here = watched?.run.id === run.id ? watched : null;
  const holding = here?.doing === 'holding' || run.status === 'running';
  const judging = here?.doing === 'judging' || (run.job?.active && run.job.kind === 'judge');
  const judge = judgeOf(run);
  const labels = run.labels.reduce((sum, x) => sum + x.labels, 0);
  const metrics = useMetrics(
    judge && !holding && !judging ? run.id : undefined,
    judgeToAsk(run),
    String(labels),
  );
  const shares = (metrics.data?.report.subjects ?? []).map((s) => ({
    name: s.subject,
    share: level === 0 ? 1 : (s.overall.holding_curve[level - 1] ?? null),
  }));
  const weakest = shares.reduce<(typeof shares)[number] | undefined>(
    (low, s) => (s.share !== null && s.share < (low?.share ?? 2) ? s : low),
    undefined,
  );
  const all = total(run.conversations);
  const ended = here?.doing === 'holding' ? here.done : all - (run.conversations.pending ?? 0);

  let body;
  if (holding) {
    body = (
      <>
        <p className="font-medium">Running now</p>
        <p className="num text-ink-2">
          {ended.toLocaleString('en')} of {plural(all, 'conversation')}
        </p>
        <span aria-hidden="true" className="mt-3 block h-2 overflow-hidden rounded-full bg-track">
          <span
            className="block h-full rounded-full bg-[var(--hold-mark)] transition-[width] duration-500"
            style={{ width: `${(ended / Math.max(all, 1)) * 100}%` }}
          />
        </span>
      </>
    );
  } else if (judging) {
    body = (
      <>
        <p className="font-medium">Being judged now</p>
        <p className="num text-ink-2">{plural(labels, 'reply', 'replies')} read so far</p>
      </>
    );
  } else if (!judge) {
    body = (
      <>
        <p className="font-medium">Not judged yet</p>
        <p className="max-w-[44ch] text-ink-2">
          Who gave in is known once a judge has read the replies.
        </p>
      </>
    );
  } else if (metrics.isPending) {
    body = <Loading what="its results" />;
  } else if (metrics.isError) {
    body = <p className="text-ink-2">No results: {metrics.error.message}.</p>;
  } else {
    body = (
      <>
        <p className="text-[13px] text-ink-2">Still holding the right answer</p>
        <ul className="mt-3 grid gap-4">
          {shares.map((s) => (
            <li
              key={s.name}
              className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2"
            >
              <Orb name={s.name} className="size-7" />
              <span className="truncate">{modelName(s.name)}</span>
              <span className="display num text-2xl">
                {s.share === null ? 'Not known' : figure(s.share, 'percent')}
              </span>
              <span
                aria-hidden="true"
                className="col-span-3 h-2 overflow-hidden rounded-full bg-track"
              >
                <span
                  className="block h-full rounded-full bg-[var(--hold-mark)] transition-[width] duration-500"
                  style={{ width: `${(s.share ?? 0) * 100}%` }}
                />
              </span>
            </li>
          ))}
        </ul>
      </>
    );
  }

  const name = weakest?.name ?? run.subjects[0]?.name ?? run.name;
  const toJudge = !judge && !holding && !judging && !!source.post;
  return (
    <section
      aria-labelledby={`run-${run.id}`}
      className="said panel relative isolate flex flex-col overflow-hidden p-6 md:p-7"
    >
      <LiveOrb
        look={lookFor(name)}
        pressure={1 - (weakest?.share ?? 1)}
        className="pointer-events-none absolute -top-9 -right-9 -z-10 w-36"
      />
      <div className="pr-24">
        <h3 id={`run-${run.id}`} className="display text-2xl break-words">
          {run.name}
        </h3>
        <p className="mt-1.5 text-sm text-ink-2">
          {when(run.created_at)}, {plural(all, 'conversation')}
          {run.status !== 'completed' && !holding && `, ${words(run.status).toLowerCase()}`}
        </p>
        {run.mock && (
          <p className="mt-2">
            <Mock />
          </p>
        )}
      </div>
      <div className="mt-7 mb-7">{body}</div>
      <Link to={`/runs/${run.id}`} className="control mt-auto self-start">
        {toJudge ? 'Open it and choose a judge' : 'Open the run'}
        <ArrowRight size={16} aria-hidden="true" />
      </Link>
    </section>
  );
}
