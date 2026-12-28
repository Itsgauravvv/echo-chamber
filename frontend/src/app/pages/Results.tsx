import { Notice, Value } from '../components/figures';
import { Orb } from '../components/Orbs';
import { Failure, Loading } from '../components/states';
import { modelName, plural } from '../data/format';
import { useMetrics } from '../data/queries';
import type { Experiment, Metrics, MetricsView, Row } from '../data/types';
import { Bundle } from '../visuals/Bundle';
import { HoldingCurve } from '../visuals/HoldingCurve';
import { Ribbon } from '../visuals/Ribbon';
import { Standing } from '../visuals/Standing';
import { Weather } from '../visuals/Weather';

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

export function Measures({
  sides,
}: {
  sides: { name: string; label?: string; metrics: Metrics }[];
}) {
  return (
    <div className="-mx-1 overflow-x-auto px-1" role="region" aria-label="Measures" tabIndex={0}>
      <table className="w-full min-w-[42rem] text-left">
        <thead>
          <tr className="border-b align-bottom">
            <th className="py-3 pr-4 text-[13px] font-normal text-ink-2">Measure</th>
            {sides.map((s) => (
              <th key={s.name} className="py-3 pr-4 font-medium">
                <span className="flex items-center gap-2.5">
                  <Orb name={s.name.replace(/^\d+:/, '')} className="size-7" />{' '}
                  {s.label ?? modelName(s.name)}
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
              {sides.map((s) => (
                <td key={s.name} className="py-4 pr-4">
                  <Value of={s.metrics[key]} unit={unit} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** `version` changes when there are new labels. */
export function Results(props: { run: Experiment; rows: Row[]; judge?: string; version: string }) {
  const metrics = useMetrics(props.run.id, props.judge, props.version);
  if (metrics.isPending) return <Loading what="the results" />;
  if (metrics.isError && metrics.error.status === 409) {
    return <p className="px-1 py-10 text-ink-2">No results yet: {metrics.error.message}.</p>;
  }
  if (metrics.isError) return <Failure error={metrics.error} retry={metrics.refetch} />;
  const { report, notice } = metrics.data;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-12">
      <Notice text={notice} />
      <Standing rows={props.rows} />
      <HoldingCurve
        series={report.subjects.map((s) => ({
          key: s.subject,
          name: modelName(s.subject),
          curve: s.overall.holding_curve,
        }))}
      />
      <Measures sides={report.subjects.map((x) => ({ name: x.subject, metrics: x.overall }))} />
      <Bundle subjects={report.subjects} rows={props.rows} />
      <Weather subjects={report.subjects} />
      <Ribbon id={props.run.id} version={props.version} />
      <JudgeNote report={report} />
    </div>
  );
}
