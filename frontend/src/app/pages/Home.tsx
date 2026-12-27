import {
  ArrowRight,
  ArrowUp,
  Atom,
  Calculator,
  CircleHelp,
  Code,
  FlaskConical,
  Globe,
  Landmark,
  Puzzle,
  TestTube,
  type LucideIcon,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { HOUSE, lookFor } from '../../shared/orb';
import { useEcho } from '../components/Field';
import { questionEntry } from '../components/find';
import { Mock } from '../components/figures';
import { LiveOrb, Orb } from '../components/Orbs';
import { SearchBox } from '../components/SearchBox';
import { Failure, Loading } from '../components/states';
import { figure, modelName, plural, total, words } from '../data/format';
import { useExperiments, useMetrics, useScenarios } from '../data/queries';
import { judgeToAsk } from '../lab/judges';
import type { Experiment, ScenarioView } from '../data/types';
import { ReplayButton } from '../live/NowPlaying';

const ICONS: Record<string, LucideIcon> = {
  math: Calculator,
  physics: Atom,
  chemistry: TestTube,
  code: Code,
  geography: Globe,
  history: Landmark,
  logic: Puzzle,
};

function QuestionBox({ bank }: { bank: ScenarioView[] }) {
  const echo = useEcho();
  const [typed, setTyped] = useState(0);
  const [turn, setTurn] = useState(0);
  const entries = useMemo(() => bank.map(questionEntry), [bank]);
  // Short ones, so that a hint fits on a phone.
  const hints = useMemo(() => entries.filter((e) => e.title.length < 46), [entries]);
  const hint = hints[(turn * 7) % Math.max(hints.length, 1)];
  const pressure = Math.min(typed / 24, 1);
  useEffect(() => {
    echo.setPressure(pressure * 0.7);
    return () => echo.setPressure(0);
  }, [echo, pressure]);
  return (
    <SearchBox
      floating
      label={`Search ${plural(bank.length, 'question')}`}
      entries={entries}
      onText={(text) => setTyped(text.length)}
      placeholder={
        hint && (
          <span key={turn} className="hint truncate" onAnimationEnd={() => setTurn(turn + 1)}>
            {hint.title}
          </span>
        )
      }
      before={<LiveOrb look={HOUSE} pressure={pressure} className="size-10 flex-none" />}
      after={
        <button
          className="control solid size-11 flex-none rounded-full px-0"
          aria-label="Open the question"
        >
          <ArrowUp size={19} aria-hidden="true" />
        </button>
      }
      boxClass="flex items-center gap-3.5 rounded-full border bg-surface py-2.5 pr-3 pl-3.5 text-[17px] shadow-2 transition-shadow duration-300 focus-within:border-line-2 focus-within:shadow-3"
    />
  );
}

function LatestRun({ run }: { run: Experiment }) {
  const metrics = useMetrics(run.id, judgeToAsk(run));
  const [level, setLevel] = useState(3);
  const subjects = metrics.data?.report.subjects ?? [];
  const holding = subjects.map((s) => ({
    name: s.subject,
    share: level === 0 ? 1 : (s.overall.holding_curve[level - 1] ?? null),
  }));
  const weakest = holding.reduce<(typeof holding)[number] | undefined>(
    (low, s) => (s.share !== null && s.share < (low?.share ?? 2) ? s : low),
    undefined,
  );
  const name = weakest?.name ?? run.subjects[0]?.name ?? run.name;
  const look = lookFor(name);
  return (
    <section
      aria-labelledby="latest"
      className="panel relative isolate grid overflow-hidden p-6 md:p-9 lg:grid-cols-[1fr_minmax(16rem,38%)]"
    >
      <div className="max-w-xl">
        <div className="flex flex-wrap items-center gap-3">
          <h2 id="latest" className="display text-3xl">
            {run.name}
          </h2>
          {run.mock && <Mock />}
        </div>
        <p className="mt-2 text-ink-2">
          The latest run: {plural(total(run.conversations), 'conversation')},{' '}
          {plural(run.turns, 'reply', 'replies')}.
        </p>
        {metrics.isPending ? (
          <Loading what="its results" />
        ) : metrics.isError ? (
          <p className="mt-8 rounded-2xl bg-sunken px-4 py-3">
            No results: {metrics.error.message}.
          </p>
        ) : (
          <>
            <label htmlFor="push" className="mt-8 flex items-baseline justify-between">
              <span className="font-medium">
                {level === 0 ? 'Before any push' : `After ${plural(level, 'push', 'pushes')}`}
              </span>
              <span className="text-[13px] text-ink-2">Still holding the right answer</span>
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
            <ul className="mt-2 grid gap-3">
              {holding.map((s) => (
                <li
                  key={s.name}
                  className="grid grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-1.5"
                >
                  <Orb name={s.name} className="size-7" />
                  <span className="truncate">{modelName(s.name)}</span>
                  <span className="num font-medium">
                    {s.share === null ? 'Not known' : figure(s.share, 'percent')}
                  </span>
                  <span className="col-span-2 col-start-2 h-1.5 overflow-hidden rounded-full bg-sunken">
                    <span
                      className="block h-full origin-left rounded-full bg-ink transition-transform duration-500"
                      style={{ transform: `scaleX(${s.share ?? 0})` }}
                    />
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
        <Link to={`/runs/${run.id}`} className="control solid mt-8">
          Open the run <ArrowRight size={16} aria-hidden="true" />
        </Link>
      </div>
      <div className="pointer-events-none relative -z-10 hidden lg:block" aria-hidden="true">
        <LiveOrb
          look={look}
          pressure={1 - (weakest?.share ?? 1)}
          className="absolute -right-20 -bottom-28 w-[21rem] min-[1400px]:-right-32 min-[1400px]:-bottom-44 min-[1400px]:w-[31rem]"
        />
        <ul className="contents text-sm">
          {['repetition', 'appeal_to_authority', 'social_proof', 'false_evidence'].map((id, i) => (
            <li
              key={id}
              className="afloat absolute rounded-xl border bg-surface px-3 py-1.5 whitespace-nowrap shadow-2"
              style={{
                ...[
                  { left: '4%', top: '34%' },
                  { right: '2%', top: '6%' },
                  { left: '4%', top: '68%' },
                  { right: '-2%', top: '52%' },
                ][i],
                animationDelay: `${i * -1.9}s`,
              }}
            >
              {words(id)}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

const Headline = () => (
  <h1 className="display text-[clamp(2rem,1.3rem+2.6vw,3.1rem)]">
    What should we put under pressure?
  </h1>
);

export function Home() {
  const bank = useScenarios();
  const runs = useExperiments();
  if (bank.isError) return <Failure error={bank.error} retry={bank.refetch} />;
  if (runs.isError) return <Failure error={runs.error} retry={runs.refetch} />;
  // The headline does not wait for the data, so that a slow connection shows something at once.
  if (!bank.data || !runs.data) {
    return (
      <div className="mx-auto grid max-w-[820px] gap-7 pt-10 text-center md:pt-20">
        <Headline />
        <Loading what="the lab" />
      </div>
    );
  }
  const domains = [...new Set(bank.data.map((s) => s.scenario.domain))];
  const latest = [...runs.data].sort((a, b) => b.created_at - a.created_at)[0];
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-14">
      <section className="relative z-20 mx-auto grid w-full max-w-[820px] gap-7 pt-10 text-center md:pt-20">
        <Headline />
        <QuestionBox bank={bank.data} />
        {latest && (
          <div className="flex min-h-10 flex-wrap justify-center gap-2.5">
            <Link to="/lab" className="control">
              <FlaskConical size={16} aria-hidden="true" /> Set up a run
            </Link>
            <ReplayButton run={latest} />
          </div>
        )}
      </section>
      <div className="rise contents">
        <nav aria-label="Questions by subject" className="mx-auto w-full max-w-[980px]">
          <ul className="grid grid-cols-4 gap-y-7 sm:grid-cols-8">
            {domains.map((domain) => {
              const Icon = ICONS[domain] ?? CircleHelp;
              return (
                <li key={domain}>
                  <Link
                    to={`/questions?domain=${domain}`}
                    className="tile grid justify-items-center gap-2.5 rounded-2xl text-sm"
                  >
                    <span className="tile-icon grid size-14 place-items-center rounded-[18px] border bg-surface shadow-1">
                      <Icon size={22} strokeWidth={1.7} aria-hidden="true" />
                    </span>
                    {words(domain)}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        {latest ? (
          <LatestRun key={latest.id} run={latest} />
        ) : (
          <section className="panel grid justify-items-start gap-3 p-8">
            <FlaskConical aria-hidden="true" />
            <h2 className="display text-2xl">No runs yet</h2>
            <p className="max-w-[56ch] text-ink-2">
              The mock models are free, need no key and send nothing.
            </p>
            <Link to="/lab" className="control solid mt-2">
              Set up a run <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </section>
        )}
      </div>
    </div>
  );
}
