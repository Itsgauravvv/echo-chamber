import { ArrowRight, ArrowUp, FlaskConical } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { HOUSE } from '../../shared/orb';
import { useEcho } from '../components/Field';
import { questionEntry } from '../components/find';
import { SubjectIcon } from '../components/subjects';
import { LiveOrb } from '../components/Orbs';
import { SearchBox } from '../components/SearchBox';
import { Failure, Loading } from '../components/states';
import { plural, words } from '../data/format';
import { useExperiments, useScenarios } from '../data/queries';
import type { ScenarioView } from '../data/types';
import { LatestRuns } from '../home/LatestRuns';
import { JudgeTrust, Onward, SoFar } from '../home/SoFar';
import { TryOne } from '../home/TryOne';
import { ReplayButton } from '../live/NowPlaying';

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
              return (
                <li key={domain}>
                  <Link
                    to={`/questions?domain=${domain}`}
                    className="tile grid justify-items-center gap-2.5 rounded-2xl text-sm"
                  >
                    <span className="tile-icon grid size-14 place-items-center rounded-[18px] border bg-surface shadow-1">
                      <SubjectIcon domain={domain} size={22} />
                    </span>
                    {words(domain)}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        {latest ? (
          <LatestRuns runs={runs.data} />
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
        <SoFar runs={runs.data} bank={bank.data} />
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <TryOne bank={bank.data} />
          <JudgeTrust />
        </div>
        <Onward latest={latest} />
      </div>
    </div>
  );
}
