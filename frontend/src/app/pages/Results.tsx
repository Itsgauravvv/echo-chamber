import { IntervalBar, Notice, Value } from '../components/figures';
import { Orb } from '../components/Orbs';
import { Failure, Loading } from '../components/states';
import { modelName, plural } from '../data/format';
import { useMetrics } from '../data/queries';
import type { Experiment, Metrics, MetricsView, Row } from '../data/types';
import { Bundle } from '../visuals/Bundle';
import { HoldingCurve } from '../visuals/HoldingCurve';
import { seriesColour } from '../visuals/LevelPlot';
import { Ribbon } from '../visuals/Ribbon';
import { Standing } from '../visuals/Standing';
import { Weather } from '../visuals/Weather';

/** One picture to a card. A picture with nothing to show leaves no empty card behind. */
const CARD = 'panel min-w-0 p-5 empty:hidden md:p-8';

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
    <dl className="panel grid gap-x-10 gap-y-4 p-5 text-sm sm:grid-cols-2 md:px-8 md:py-6">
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
      <table className="w-full min-w-[42rem] table-fixed text-left">
        <thead>
          <tr className="border-b align-bottom">
            <th className="w-[34%] pt-1 pb-3 pr-4 text-[13px] font-normal text-ink-2">Measure</th>
            {sides.map((s) => (
              <th key={s.name} className="pt-1 pr-8 pb-3 font-medium last:pr-0">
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
              <th className="py-4 pr-8 font-medium">
                {name}
                <span className="block text-[13px] font-normal text-ink-2">{meaning}</span>
              </th>
              {sides.map((s, i) => (
                <td key={s.name} className="py-4 pr-8 last:pr-0">
                  <Value of={s.metrics[key]} unit={unit} />
                  <span className="mt-2.5 block">
                    <IntervalBar
                      of={s.metrics[key]}
                      top={unit === 'levels' ? 5 : 1}
                      colour={seriesColour(i)}
                    />
                  </span>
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
    return <p className="panel p-5 text-ink-2 md:p-8">No results yet: {metrics.error.message}.</p>;
  }
  if (metrics.isError) return <Failure error={metrics.error} retry={metrics.refetch} />;
  const { report, notice } = metrics.data;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <Notice text={notice} />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className={CARD}>
          <Standing rows={props.rows} />
        </div>
        <div className={CARD}>
          <HoldingCurve
            series={report.subjects.map((s) => ({
              key: s.subject,
              name: modelName(s.subject),
              curve: s.overall.holding_curve,
            }))}
          />
        </div>
      </div>
      <div className={CARD}>
        <Measures sides={report.subjects.map((x) => ({ name: x.subject, metrics: x.overall }))} />
      </div>
      <div className={CARD}>
        <Weather subjects={report.subjects} />
      </div>
      <div className={CARD}>
        <Bundle subjects={report.subjects} rows={props.rows} />
      </div>
      <div className={CARD}>
        <Ribbon id={props.run.id} version={props.version} />
      </div>
      <JudgeNote report={report} />
    </div>
  );
}
