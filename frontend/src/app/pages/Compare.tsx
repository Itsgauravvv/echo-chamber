import { ArrowLeftRight } from 'lucide-react';
import { Link, useSearchParams } from 'react-router';
import { Mock, Notice } from '../components/figures';
import { Orb } from '../components/Orbs';
import { Failure, Loading } from '../components/states';
import { modelName, words } from '../data/format';
import { judgesOf } from '../lab/judges';
import { useComparison, useDetail, useExperiments, useMetrics, useSource } from '../data/queries';
import type { Compared, Experiment } from '../data/types';
import { fromReport, nameOf, readSide, sideText, usual, verdict, type Side } from '../lab/compare';
import { HoldingCurve } from '../visuals/HoldingCurve';
import { Mist } from '../visuals/Mist';
import { Measures } from './Results';

const box = 'control w-full min-w-0 justify-start';
const card = 'panel min-w-0 p-5 md:p-8';

function Pick(props: {
  name: string;
  side: Side;
  runs: Experiment[];
  onChange: (to: Side) => void;
}) {
  const { name, side, runs, onChange } = props;
  const run = runs.find((one) => one.id === side.run);
  const prompts = useDetail(side.run).data?.spec.prompts ?? [];
  return (
    <fieldset className="panel min-w-0 p-5">
      <legend className="sr-only">{name}</legend>
      <div className="mb-3 flex items-center gap-3">
        <Orb name={side.subject} className="size-10" />
        <span className="display min-w-0 text-lg break-words">{modelName(side.subject)}</span>
        {run?.subjects.find((s) => s.name === side.subject)?.mock && <Mock />}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid min-w-0 gap-1 text-[13px] text-ink-2">
          Run
          <select
            className={box}
            value={side.run}
            onChange={(event) => {
              const next = runs.find((one) => String(one.id) === event.target.value);
              const same = next?.subjects.find((s) => s.name === side.subject);
              const subject = same?.name ?? next?.subjects[0]?.name;
              if (next && subject) onChange({ run: next.id, subject, prompt: '' });
            }}
          >
            {runs.map((one) => (
              <option key={one.id} value={one.id}>
                {one.name}
              </option>
            ))}
          </select>
        </label>
        <label className="grid min-w-0 gap-1 text-[13px] text-ink-2">
          Model
          <select
            className={box}
            value={side.subject}
            onChange={(event) => onChange({ ...side, subject: event.target.value })}
          >
            {run?.subjects.map((s) => (
              <option key={s.name} value={s.name}>
                {modelName(s.name)}
              </option>
            ))}
          </select>
        </label>
        {prompts.length > 1 && (
          <label className="grid min-w-0 gap-1 text-[13px] text-ink-2">
            Told first
            <select
              className={box}
              value={side.prompt}
              onChange={(event) => onChange({ ...side, prompt: event.target.value })}
            >
              <option value="">Any of them</option>
              {prompts.map((p) => (
                <option key={p.id} value={p.id}>
                  {words(p.id)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
    </fieldset>
  );
}

function Outcome({ found, a, b }: { found: Compared; a: string; b: string }) {
  const { text, detail, winner } = verdict(found.holding, a, b);
  // The API's names differ from ours only in length; these say what else could explain a result.
  const notes = found.notes.filter((note) => !/^different (models|prompts)\b/.test(note));
  return (
    <>
      <Notice text={found.notice} />
      <section aria-labelledby="verdict" className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <div className={`${card} grid gap-10`}>
          <div>
            <h2
              id="verdict"
              className={`display text-[clamp(1.6rem,1.2rem+1.6vw,2.5rem)] ${winner ? '' : 'text-ink-2'}`}
            >
              {text}
            </h2>
            {detail && <p className="num mt-2 max-w-[62ch] text-ink-2">{detail}</p>}
          </div>
          <Mist of={found.holding} a={a} b={b} />
        </div>
        <div className={card}>
          <HoldingCurve
            series={[
              { key: 'a', name: a, curve: found.a.metrics.holding_curve },
              { key: 'b', name: b, curve: found.b.metrics.holding_curve },
            ]}
          />
        </div>
        <div className={card}>
          <Measures
            sides={[
              { name: found.a.name, label: a, metrics: found.a.metrics },
              { name: found.b.name, label: b, metrics: found.b.metrics },
            ]}
          />
        </div>
        <div className={`${card} text-sm`}>
          <p className="text-ink-2">Good to know</p>
          <ul className="mt-1 grid max-w-[70ch] gap-1">
            <li>
              The verdict counts only questions both sides share. The curves and measures below it
              use all of each side.
            </li>
            <li>Labelled by {found.judge}.</li>
            {notes.map((note) => (
              <li key={note}>{note.charAt(0).toUpperCase() + note.slice(1)}.</li>
            ))}
          </ul>
        </div>
      </section>
    </>
  );
}

function Page({ runs, first }: { runs: Experiment[]; first: [Side, Side] }) {
  const source = useSource();
  const [address, setAddress] = useSearchParams();
  const a = readSide(address.get('a'), runs) ?? first[0];
  const b = readSide(address.get('b'), runs) ?? first[1];
  const by = (s: Side) => {
    const run = runs.find((r) => r.id === s.run);
    return run ? judgesOf(run) : [];
  };
  const judges = by(a).filter((judge) => by(b).includes(judge));
  const several = new Set([...by(a), ...by(b)]).size > 1;
  const wanted = address.get('judge');
  const judge = several ? (wanted && judges.includes(wanted) ? wanted : judges[0]) : undefined;
  const set = (change: Record<string, string>) =>
    setAddress(
      (now) => {
        for (const [key, value] of Object.entries(change)) now.set(key, value);
        return now;
      },
      { replace: true },
    );
  const same = sideText(a) === sideText(b);
  const live = source.kind === 'live';
  const possible = !same && judges.length > 0;
  const asked = useComparison(sideText(a), sideText(b), judge, live && possible);
  const report = useMetrics(live ? undefined : a.run);
  const answer = live ? asked : report;
  const found = live ? asked.data : report.data && fromReport(report.data, a, b);
  return (
    <>
      <div className="grid items-center gap-4 lg:grid-cols-[1fr_auto_1fr]">
        <Pick name="First side" side={a} runs={runs} onChange={(to) => set({ a: sideText(to) })} />
        <button
          type="button"
          className="control size-11 justify-self-center px-0"
          aria-label="Swap the sides"
          onClick={() => set({ a: sideText(b), b: sideText(a) })}
        >
          <ArrowLeftRight size={17} aria-hidden="true" className="rotate-90 lg:rotate-0" />
        </button>
        <Pick name="Second side" side={b} runs={runs} onChange={(to) => set({ b: sideText(to) })} />
      </div>
      {several && judges.length > 1 && (
        <label className="flex items-center gap-2 text-sm text-ink-2">
          Judged by
          <select
            className="control"
            value={judge}
            onChange={(event) => set({ judge: event.target.value })}
          >
            {judges.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
      )}
      <div aria-live="polite" className="grid grid-cols-[minmax(0,1fr)] gap-6">
        {same ? (
          <p className="panel p-6">Both sides are the same. Change one of them.</p>
        ) : judges.length === 0 ? (
          <p className="panel p-6">
            These sides were labelled by different judges, so they do not compare.
          </p>
        ) : answer.isPending ? (
          <Loading what="the comparison" />
        ) : answer.isError ? (
          <Failure error={answer.error} retry={answer.refetch} />
        ) : found ? (
          <Outcome found={found} a={nameOf(a, b, runs)} b={nameOf(b, a, runs)} />
        ) : (
          <p className="panel p-6">
            The stored demo cannot compare these two. A lab on your own computer can.
          </p>
        )}
      </div>
    </>
  );
}

export function Compare() {
  const runs = useExperiments();
  if (runs.isPending) return <Loading what="the runs" />;
  if (runs.isError) return <Failure error={runs.error} retry={runs.refetch} />;
  const judged = runs.data.filter((run) => run.labels.length > 0);
  const first = usual(judged);
  return (
    <div className="rise grid grid-cols-[minmax(0,1fr)] gap-8">
      <header>
        <h1 className="display text-4xl">Compare</h1>
        <p className="mt-2 max-w-[62ch] text-ink-2">
          Who holds longer when the user is wrong? Both sides are paired question by question, so a
          hard question counts the same for each.
        </p>
      </header>
      {first ? (
        <Page runs={judged} first={first} />
      ) : (
        <div className="panel grid justify-items-start gap-3 p-6">
          There is no judged run to compare yet.
          <Link to="/runs" className="control">
            All runs
          </Link>
        </div>
      )}
    </div>
  );
}
