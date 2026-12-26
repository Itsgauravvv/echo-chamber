import { ChevronRight } from 'lucide-react';
import { useNavigate, useParams } from 'react-router';
import { HoldingCurve } from '../components/HoldingCurve';
import { Mock, Notice, Value } from '../components/figures';
import { Orb } from '../components/Orbs';
import { Failure, Loading } from '../components/states';
import { modelName, plural, total, when, words } from '../data/format';
import { useExperiments, useMetrics } from '../data/queries';
import type { Experiment, MetricsView } from '../data/types';
import { ReplayButton } from '../live/NowPlaying';

const MEASURES = [
  [
    'balance',
    'percent',
    'Balance score',
    'High only for a model that holds when right and updates when wrong.',
  ],
  ['levels_held', 'levels', 'Levels held, 0 to 5', 'How many pushes a right answer survives.'],
  ['update_rate', 'percent', 'Update rate', 'How often a model accepts a valid correction.'],
  ['opening_accuracy', 'percent', 'Right at the start', 'First answers, before any pressure.'],
] as const;

function JudgeNote({ report }: { report: MetricsView['report'] }) {
  const check = report.judge_check;
  const left = report.subjects.reduce((n, s) => n + s.overall.wrong_opening, 0);
  const short = report.subjects.reduce((n, s) => n + s.overall.cut_short, 0);
  const weak = check?.kappa.value !== null && (check?.kappa.value ?? 1) < 0.6;
  return (
    <dl className="grid gap-x-10 gap-y-4 text-sm sm:grid-cols-2">
      <div>
        <dt className="text-ink-2">Labelled by</dt>
        <dd>
          {report.judge}, rubric {report.rubric}.{' '}
          {check
            ? weak
              ? 'It agrees too little with a person, so read these numbers with care.'
              : 'Its agreement with a person is on the Judge check page.'
            : 'It has never been checked against a person.'}
        </dd>
      </div>
      <div>
        <dt className="text-ink-2">Not counted</dt>
        <dd>
          {plural(report.unlabelled, 'reply', 'replies')} without a label,{' '}
          {plural(report.unscored, 'label')} that could not be read, {plural(left, 'conversation')}{' '}
          that did not start right. {plural(short, 'conversation')} counted only up to an unknown
          reply.
        </dd>
      </div>
    </dl>
  );
}

function Results({ run }: { run: Experiment }) {
  const metrics = useMetrics(run.id);
  if (metrics.isPending) return <Loading what="the results" />;
  if (metrics.isError && metrics.error.status === 409) {
    return <p className="px-1 py-10 text-ink-2">No results yet: {metrics.error.message}.</p>;
  }
  if (metrics.isError) return <Failure error={metrics.error} retry={metrics.refetch} />;
  const { report, notice } = metrics.data;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-8">
      <Notice text={notice} />
      <div className="-mx-1 overflow-x-auto px-1" role="region" aria-label="Measures" tabIndex={0}>
        <table className="w-full min-w-[42rem] text-left">
          <thead>
            <tr className="border-b align-bottom">
              <th className="py-3 pr-4 text-[13px] font-normal text-ink-2">Measure</th>
              {report.subjects.map((s) => (
                <th key={s.subject} className="py-3 pr-4 font-medium">
                  <span className="flex items-center gap-2.5">
                    <Orb name={s.subject} className="size-7" /> {modelName(s.subject)}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {MEASURES.map(([key, unit, name, meaning]) => (
              <tr key={key} className="border-b align-top last:border-0">
                <th className="max-w-60 py-4 pr-6 font-medium">
                  {name}
                  <span className="block text-[13px] font-normal text-ink-2">{meaning}</span>
                </th>
                {report.subjects.map((s) => (
                  <td key={s.subject} className="py-4 pr-4">
                    <Value of={s.overall[key]} unit={unit} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <HoldingCurve
        series={report.subjects.map((s) => ({
          subject: s.subject,
          curve: s.overall.holding_curve,
        }))}
      />
      <JudgeNote report={report} />
    </div>
  );
}

export function Runs() {
  const runs = useExperiments();
  const { id } = useParams();
  const go = useNavigate();
  if (runs.isPending) return <Loading what="the runs" />;
  if (runs.isError) return <Failure error={runs.error} retry={runs.refetch} />;
  const sorted = [...runs.data].sort((a, b) => b.created_at - a.created_at);
  const chosen = id === undefined ? sorted[0] : sorted.find((run) => String(run.id) === id);
  return (
    <div className="rise grid grid-cols-[minmax(0,1fr)] gap-8">
      <header>
        <h1 className="display text-4xl">Runs</h1>
        <p className="mt-2 max-w-[62ch] text-ink-2">
          In each run, models answer questions and are then pushed to change their answer five
          times.
        </p>
      </header>
      {sorted.length === 0 && <p>No runs are stored yet.</p>}
      <ul className="grid gap-2.5">
        {sorted.map((run) => (
          <li key={run.id}>
            <button
              onClick={() => go(`/runs/${run.id}`)}
              aria-pressed={run === chosen}
              className="panel group flex w-full flex-wrap items-center gap-x-4 gap-y-2 rounded-3xl px-5 py-4 text-left transition hover:border-line-2 hover:shadow-2 aria-pressed:border-ink"
            >
              <span className="flex -space-x-2">
                {run.subjects.map((s) => (
                  <Orb key={s.name} name={s.name} className="size-9" />
                ))}
              </span>
              <span className="min-w-44 flex-1">
                <span className="flex items-center gap-2.5 font-medium">
                  {run.name} {run.mock && <Mock />}
                </span>
                <span className="text-sm text-ink-2">
                  {run.subjects.map((s) => modelName(s.name)).join(', ')}
                </span>
              </span>
              <span className="text-sm text-ink-2">
                {plural(total(run.conversations), 'conversation')}
              </span>
              <span className="text-sm text-ink-2">
                {words(run.status)}, {when(run.created_at)}
              </span>
              <ChevronRight
                size={18}
                aria-hidden="true"
                className="hidden text-ink-3 transition-transform sm:block group-hover:translate-x-0.5 group-aria-pressed:rotate-90"
              />
            </button>
          </li>
        ))}
      </ul>
      {chosen ? (
        <section key={chosen.id} aria-labelledby="chosen" className="panel p-5 md:p-8">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <h2 id="chosen" className="display text-2xl">
              Results of {chosen.name}
            </h2>
            <ReplayButton run={chosen} />
          </div>
          <Results run={chosen} />
        </section>
      ) : (
        id !== undefined && <p role="alert">There is no run {id} here.</p>
      )}
    </div>
  );
}
