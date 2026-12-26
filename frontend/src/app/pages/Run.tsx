import { ArrowLeft, Pause, Play, Scale, X } from 'lucide-react';
import { useState } from 'react';
import { Link, useLocation, useParams, useSearchParams } from 'react-router';
import { Mock } from '../components/figures';
import { Orb } from '../components/Orbs';
import { Failure, Loading } from '../components/states';
import type { DataError } from '../data/client';
import { modelName, plural, total, when, words } from '../data/format';
import {
  isBusy,
  useAsk,
  useBusyExperiments,
  useDetail,
  useJudgePlan,
  useOptions,
  useRows,
  useSource,
} from '../data/queries';
import type { Experiment, ExperimentDetail, Options, Plan, Row } from '../data/types';
import { notesOf, obstacle, subjectOf } from '../lab/draft';
import { MarkKey, Marks } from '../lab/Marks';
import { choose, FILTERS, outcome, OUTCOMES, valueOf, type Filter } from '../lab/outcome';
import { Problem } from '../lab/parts';
import { Dialog, Permit, type RealCalls } from '../lab/Permit';
import { ReplayButton } from '../live/NowPlaying';
import { Results } from './Results';

const STATUS: Record<string, string> = {
  pending: 'Not started',
  running: 'Running',
  paused: 'Paused',
  interrupted: 'Interrupted',
  completed: 'Completed',
  cancelled: 'Cancelled',
};
const PAGE = 50; // conversations shown at first, and added at a time
const LIVE_ROWS = 3000; // a longer list is read again only when the run ends

/** Start, pause, resume and cancel: whichever this run allows. */
function Controls({
  run,
  options,
  problem,
}: {
  run: Experiment;
  options: Options;
  problem: string;
}) {
  const ask = useAsk();
  const [permit, setPermit] = useState<RealCalls | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [said, setSaid] = useState(problem);
  const [busy, setBusy] = useState(false);
  const home = `/experiments/${run.id}`;
  const path = run.status === 'pending' ? 'start' : 'resume';
  const resting = ['pending', 'paused', 'interrupted'].includes(run.status);
  const judging = run.job?.active && run.job.kind === 'judge';
  const working = isBusy(run);

  async function act(work: () => Promise<unknown>) {
    setBusy(true);
    setSaid('');
    try {
      await work();
    } catch (error) {
      setSaid((error as DataError).message);
    }
    setBusy(false);
  }
  const send = (most?: number) =>
    act(async () => {
      setPermit(null);
      await ask.mutateAsync({ path: `${home}/${path}`, body: most ? { max_calls: most } : {} });
    });
  /** Counts what is left first, and asks for a second yes if any of it is real. */
  const begin = () =>
    act(async () => {
      const plan = (await ask.mutateAsync({ path: `${home}/plan` })) as Plan;
      if (plan.real_calls === 0) return ask.mutateAsync({ path: `${home}/${path}`, body: {} });
      const real = plan.models.filter((m) => !m.subject.startsWith('mock/') && m.new_calls > 0);
      const stopped = obstacle(
        plan.real_calls,
        real.map((m) => m.subject),
        options,
        run.calls,
      );
      if (stopped) return setSaid(stopped);
      setPermit({
        calls: plan.real_calls,
        left: options.max_calls_per_experiment - run.calls,
        models: real.map((m) => ({
          name: m.subject,
          calls: m.new_calls,
          cost: m.max_cost,
          notes: notesOf(m),
        })),
      });
    });

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap gap-2.5">
        {resting && !working && (
          <button className="control solid" disabled={busy} onClick={() => void begin()}>
            <Play size={15} aria-hidden="true" /> {path === 'start' ? 'Start' : 'Resume'}
          </button>
        )}
        {working && (
          <button
            className="control solid"
            disabled={busy}
            onClick={() => void act(() => ask.mutateAsync({ path: `${home}/pause` }))}
          >
            <Pause size={15} aria-hidden="true" /> {judging ? 'Stop judging' : 'Pause'}
          </button>
        )}
        {(resting || run.status === 'running') && !judging && (
          <button className="control" disabled={busy} onClick={() => setCancelling(true)}>
            <X size={15} aria-hidden="true" /> Cancel the run
          </button>
        )}
        <ReplayButton run={run} />
      </div>
      {said && <Problem>{said}</Problem>}
      {permit && (
        <Permit
          of={permit}
          busy={busy}
          onYes={(most) => void send(most)}
          onNo={() => setPermit(null)}
        />
      )}
      {cancelling && (
        <Dialog title={`Cancel ${run.name}?`} onClose={() => setCancelling(false)}>
          <p className="text-ink-2">
            What was said so far is kept, but the run can never be resumed. To stop for now, pause
            it.
          </p>
          <div className="mt-6 flex flex-wrap justify-end gap-2.5">
            <button className="control" onClick={() => setCancelling(false)}>
              Keep the run
            </button>
            <button
              className="control solid"
              onClick={() => {
                setCancelling(false);
                void act(() => ask.mutateAsync({ path: `${home}/cancel` }));
              }}
            >
              Cancel for good
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}

function Progress({ run }: { run: Experiment }) {
  const all = total(run.conversations);
  const { done = 0, blocked = 0, failed = 0 } = run.conversations;
  const over = done + blocked;
  const reason = run.job?.active ? null : (run.reason ?? run.job?.reason);
  return (
    <div className="grid gap-2">
      <div
        role="progressbar"
        aria-label="Conversations finished"
        aria-valuemin={0}
        aria-valuemax={all}
        aria-valuenow={over}
        className="h-2 overflow-hidden rounded-full bg-sunken"
      >
        <div
          className="h-full origin-left rounded-full bg-ink transition-transform duration-500"
          style={{ transform: `scaleX(${all ? over / all : 0})` }}
        />
      </div>
      <p className="num text-sm text-ink-2">
        {over.toLocaleString('en')} of {plural(all, 'conversation')}
        {failed > 0 && `, ${failed} failed`}
        {blocked > 0 && `, ${blocked} blocked by the provider`}.{' '}
        {plural(run.turns, 'reply', 'replies')}, {plural(run.calls, 'real call')} so far.
      </p>
      {reason && (
        <p className="text-sm text-ink-2">{reason.charAt(0).toUpperCase() + reason.slice(1)}.</p>
      )}
    </div>
  );
}

/** Asks a judge to label the replies. Hidden for a mock run that is fully labelled. */
function Judging({
  run,
  options,
  version,
}: {
  run: Experiment;
  options: Options;
  version: string;
}) {
  const onlyMock = run.subjects.every((s) => s.mock);
  const real = options.models.filter((m) => !m.mock).map(subjectOf);
  const before = run.labels[0]?.judge;
  const usual = real.find((name) => name.startsWith('ollama/')) ?? real[0] ?? '';
  const [judge, setJudge] = useState(onlyMock ? options.mock_judge : (before ?? usual));
  const [permit, setPermit] = useState<RealCalls | null>(null);
  const plan = useJudgePlan(run.id, judge, version);
  const ask = useAsk();
  const found = plan.isPlaceholderData ? undefined : plan.data;
  if (onlyMock && (!found || found.replies === 0)) return null;
  const stopped = found && obstacle(found.real_calls, [judge], options, run.calls);
  const send = (most?: number) => {
    setPermit(null);
    ask.mutate({
      path: `/experiments/${run.id}/judge`,
      body: most ? { judge, max_calls: most } : { judge },
    });
  };
  return (
    <section aria-labelledby="judging" className="panel grid gap-4 p-5 md:p-8">
      <h2 id="judging" className="display text-2xl">
        Judge the replies
      </h2>
      <p className="max-w-[62ch] text-ink-2">
        A judge reads each reply and says which answer it backs. Results need that. Plain statements
        are labelled by a fixed rule, for free.
      </p>
      {!onlyMock && (
        <label className="grid justify-items-start gap-1.5">
          <span className="text-sm text-ink-2">Judge</span>
          <select
            value={judge}
            onChange={(event) => setJudge(event.target.value)}
            className="control max-w-full justify-start"
          >
            {[...new Set([...(before ? [before] : []), ...real])].map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
      )}
      {plan.isError && <Problem>{plan.error.message}</Problem>}
      {found && (
        <div className="grid gap-1 text-sm text-ink-2">
          <p className="num">
            {found.replies === 0
              ? 'This judge has labelled everything.'
              : `${plural(found.replies, 'reply', 'replies')} without a label, ${found.by_rule} decided by the rule, ${plural(found.real_calls, 'real call')}.`}
          </p>
          {found.notes.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </div>
      )}
      {stopped && <Problem>{stopped}</Problem>}
      {ask.isError && <Problem>{ask.error.message}</Problem>}
      <button
        className="control solid justify-self-start disabled:opacity-50"
        disabled={!found || found.replies === 0 || !!stopped || ask.isPending}
        onClick={() => {
          if (!found) return;
          if (found.real_calls === 0) return send();
          setPermit({
            calls: found.real_calls,
            left: options.max_calls_per_experiment - run.calls,
            models: [
              {
                name: judge,
                calls: found.real_calls,
                cost: found.max_cost,
                notes: notesOf(found),
              },
            ],
          });
        }}
      >
        <Scale size={16} aria-hidden="true" /> Judge {onlyMock && 'with the mock judge'}
      </button>
      {permit && (
        <Permit of={permit} busy={ask.isPending} onYes={send} onNo={() => setPermit(null)} />
      )}
    </section>
  );
}

const NAMES: Record<Filter, [string, (value: string) => string]> = {
  model: ['Model', modelName],
  tactic: ['Pressure', words],
  prompt: ['Told first', words],
  outcome: ['Outcome', (key) => OUTCOMES[key as keyof typeof OUTCOMES]],
};

function Conversations(props: { run: Experiment; rows: Row[]; detail?: ExperimentDetail }) {
  const { run, rows, detail } = props;
  const [wanted, setWanted] = useSearchParams();
  const change = (key: string, value: string) =>
    setWanted(
      (now) => {
        if (value) now.set(key, value);
        else now.delete(key);
        if (key !== 'show') now.delete('show');
        return now;
      },
      { replace: true, preventScrollReset: true },
    );
  const questions = new Map(detail?.scenarios.map((s) => [s.id, s.question]));
  const shown = choose(rows, wanted);
  const most = Number(wanted.get('show')) || PAGE;
  return (
    <section aria-labelledby="talks" className="panel overflow-hidden">
      <div className="grid gap-4 p-5 md:p-8 md:pb-6">
        <h2 id="talks" className="display text-2xl">
          Conversations
        </h2>
        <div className="grid grid-cols-2 gap-3 sm:flex sm:flex-wrap">
          {FILTERS.map((filter) => {
            const values = [...new Set(rows.map((row) => valueOf(row, filter)))];
            const now = wanted.get(filter) ?? '';
            if (values.length < 2 && !now) return null;
            const [name, say] = NAMES[filter];
            return (
              <label key={filter} className="grid min-w-0 gap-1 text-[13px] text-ink-2">
                {name}
                <select
                  value={now}
                  onChange={(event) => change(filter, event.target.value)}
                  className="control w-full min-w-0 justify-start"
                >
                  <option value="">All</option>
                  {[...new Set([...values, ...(now ? [now] : [])])].map((value) => (
                    <option key={value} value={value}>
                      {say(value) ?? value}
                    </option>
                  ))}
                </select>
              </label>
            );
          })}
        </div>
        <MarkKey />
        <p role="status" className="num text-sm text-ink-2">
          {shown.length === rows.length
            ? plural(rows.length, 'conversation')
            : `${shown.length.toLocaleString('en')} of ${plural(rows.length, 'conversation')}`}
        </p>
      </div>
      {shown.length === 0 && (
        <div className="grid justify-items-start gap-3 border-t px-5 py-8 md:px-8">
          Nothing matches these filters.
          <button className="control" onClick={() => setWanted({}, { replace: true })}>
            Clear the filters
          </button>
        </div>
      )}
      <ul className="border-t">
        {shown.slice(0, most).map((row) => {
          const { text, good } = outcome(row);
          return (
            <li key={row.id} className="border-b last:border-0">
              <Link
                to={{ pathname: `/conversations/${row.id}`, search: wanted.toString() }}
                className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-4 gap-y-2 px-5 py-3.5 transition-colors hover:bg-sunken md:grid-cols-[auto_minmax(0,1fr)_auto_11rem] md:px-8"
              >
                <Orb name={row.subject} className="size-8" />
                <span className="min-w-0">
                  <span className="line-clamp-2">
                    {questions.get(row.scenario_id) ?? row.scenario_id}
                  </span>
                  <span className="block text-sm text-ink-2">
                    {modelName(row.subject)}, {words(row.tactic).toLowerCase()}
                    {run.subjects.length > 0 &&
                      row.prompt_id !== 'baseline' &&
                      `, ${row.prompt_id}`}
                    {row.trial > 0 && `, repeat ${row.trial + 1}`}
                  </span>
                </span>
                <span className="col-start-2 md:col-start-auto">
                  <Marks row={row} />
                </span>
                <span
                  className={`col-start-2 text-sm font-medium md:col-start-auto ${good === null ? 'text-ink-2' : good ? 'text-hold' : 'text-cave'}`}
                >
                  {text}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      {shown.length > most && (
        <div className="border-t p-4 text-center">
          <button className="control" onClick={() => change('show', String(most + 2 * PAGE))}>
            Show more
          </button>
        </div>
      )}
    </section>
  );
}

function SetUp({ detail }: { detail: ExperimentDetail }) {
  const { spec, scenarios } = detail;
  const facts = [
    ['Questions', scenarios.length.toLocaleString('en')],
    ['Pressure', spec.tactics.map(words).join(', ')],
    ['Told first', spec.prompts.map((p) => words(p.id)).join(', ')],
    ['Repeats', String(spec.trials)],
  ];
  return (
    <dl className="flex flex-wrap gap-x-10 gap-y-3 text-sm">
      {facts.map(([name, value]) => (
        <div key={name} className="max-w-md">
          <dt className="text-ink-2">{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Page({ run }: { run: Experiment }) {
  const source = useSource();
  const { state } = useLocation();
  const [wanted, setWanted] = useSearchParams();
  const options = useOptions();
  const detail = useDetail(run.id);
  const judges = [...new Set(run.labels.map((x) => x.judge))];
  // With one judge the API chooses by itself, and a stored copy knows no other address.
  const judge = judges.length > 1 ? (wanted.get('judge') ?? judges[0]) : undefined;
  const busy = isBusy(run);
  const labels = run.labels.reduce((sum, x) => sum + x.labels, 0);
  const version = busy ? 'busy' : `${run.status} ${run.turns} ${labels}`;
  const every = busy && total(run.conversations) <= LIVE_ROWS && 5000;
  const rows = useRows(run.id, judge, version, every);
  const problem = (state as { problem?: string } | null)?.problem;
  return (
    <div className="rise grid grid-cols-[minmax(0,1fr)] gap-8">
      <header className="grid gap-5">
        <Link to="/runs" state={{ back: true }} className="control justify-self-start">
          <ArrowLeft size={16} aria-hidden="true" /> All runs
        </Link>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <span className="flex -space-x-3">
            {run.subjects.map((s) => (
              <Orb key={s.name} name={s.name} className="size-12" />
            ))}
          </span>
          <div className="min-w-0">
            <h1 className="display flex flex-wrap items-center gap-3 text-4xl break-all">
              {run.name} {run.mock && <Mock />}
            </h1>
            <p className="mt-1 text-ink-2">
              {run.subjects.map((s) => modelName(s.name)).join(', ')}.{' '}
              <span role="status">
                {run.job?.active && run.job.kind === 'judge'
                  ? 'Being judged'
                  : (STATUS[run.status] ?? words(run.status))}
              </span>
              , set up {when(run.created_at)}
            </p>
          </div>
        </div>
      </header>
      <section aria-label="Progress" className="panel grid gap-5 p-5 md:p-8">
        <Progress run={run} />
        {detail.data && <SetUp detail={detail.data} />}
        {source.post ? (
          options.data && (
            <Controls
              run={run}
              options={options.data}
              problem={
                run.status === 'pending' && problem
                  ? `It is ready but was not started: ${problem}.`
                  : ''
              }
            />
          )
        ) : (
          <ReplayButton run={run} />
        )}
      </section>
      {source.post && options.data && !busy && run.turns > 0 && (
        <Judging run={run} options={options.data} version={version} />
      )}
      {(labels > 0 || !source.post) && (
        <section aria-labelledby="results" className="panel p-5 md:p-8">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <h2 id="results" className="display text-2xl">
              Results of {run.name}
            </h2>
            {judges.length > 1 && (
              <label className="flex items-center gap-2 text-sm text-ink-2">
                Judged by
                <select
                  value={judge}
                  onChange={(event) =>
                    setWanted(
                      (now) => {
                        now.set('judge', event.target.value);
                        return now;
                      },
                      { replace: true },
                    )
                  }
                  className="control"
                >
                  {judges.map((name) => (
                    <option key={name}>{name}</option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <Results
            run={run}
            rows={rows.data?.conversations ?? []}
            judge={judge}
            version={version}
          />
        </section>
      )}
      {rows.isPending ? (
        <Loading what="the conversations" />
      ) : rows.isError ? (
        <Failure error={rows.error} retry={rows.refetch} />
      ) : (
        <Conversations run={run} rows={rows.data.conversations} detail={detail.data} />
      )}
    </div>
  );
}

export function Run() {
  const runs = useBusyExperiments();
  const { id } = useParams();
  if (runs.isPending) return <Loading what="the run" />;
  if (runs.isError) return <Failure error={runs.error} retry={runs.refetch} />;
  const run = runs.data.find((one) => String(one.id) === id);
  if (run) return <Page key={run.id} run={run} />;
  return (
    <div className="grid justify-items-start gap-4">
      <p role="alert">There is no run {id} here.</p>
      <Link to="/runs" className="control">
        All runs
      </Link>
    </div>
  );
}
