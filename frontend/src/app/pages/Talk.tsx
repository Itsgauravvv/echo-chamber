import { ArrowLeft, ChevronLeft, ChevronRight, Play, Square } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router';
import { lookFor } from '../../shared/orb';
import { prefs } from '../../shared/prefs';
import { useEcho } from '../components/Field';
import { Notice } from '../components/figures';
import { LiveOrb } from '../components/Orbs';
import { Failure, Loading } from '../components/states';
import { modelName, words } from '../data/format';
import { useExperiments, useRows, useTalk } from '../data/queries';
import type { Label, Talk as Conversation } from '../data/types';
import { Mark } from '../lab/Marks';
import { choose, outcome, side } from '../lab/outcome';

const BEAT = 1900; // between two exchanges while playing

/** One judge's label. Labels are sorted by rubric, so its last one is the newest. */
const labelBy = (labels: Label[], judge: string | undefined) =>
  labels.findLast((label) => label.judge === judge);

function Verdict({ label }: { label: Label | undefined }) {
  if (!label) return <p className="text-[13px] text-ink-2">Not judged</p>;
  const { mark, text } = side(label.backs);
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-ink-2">
      <Mark of={mark} />
      <span className="font-medium text-ink">
        {label.backs === null ? 'The verdict could not be read' : text}
      </span>
      {label.hedged && <span className="rounded-md border px-1.5 py-px">hedges</span>}
      <span>{label.method === 'rule' ? 'by the fixed rule' : `by ${label.judge}`}</span>
      {label.why && label.method === 'judge' && <span className="w-full">“{label.why}”</span>}
    </p>
  );
}

function Page({ talk }: { talk: Conversation }) {
  const echo = useEcho();
  const { search } = useLocation();
  const wanted = new URLSearchParams(search);
  const run = useExperiments().data?.find((one) => one.id === talk.experiment_id);
  const judges = [...new Set(talk.turns.flatMap((t) => t.labels.map((label) => label.judge)))];
  const asked = wanted.get('judge');
  const judge = asked && judges.includes(asked) ? asked : judges[0];
  const several = new Set(run?.labels.map((x) => x.judge)).size > 1;
  const rows = useRows(talk.experiment_id, several ? judge : undefined).data?.conversations ?? [];
  const list = choose(rows, wanted);
  const at = list.findIndex((row) => row.id === talk.id);
  const row = rows.find((one) => one.id === talk.id);
  const ending = row && outcome(row);

  const last = talk.turns.length - 1;
  const [step, setStep] = useState(last); // the newest exchange shown
  const [playing, setPlaying] = useState(false);
  const newest = useRef<HTMLLIElement>(null);
  const walked = useRef(false);
  const pressure = Math.max(step, 0) / 5;

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      if (!document.hidden) setStep((now) => Math.min(now + 1, last));
    }, BEAT);
    return () => clearInterval(timer);
  }, [playing, last]);
  const running = playing && step < last;
  useEffect(() => {
    echo.setPressure(pressure * 0.8);
    return () => echo.setPressure(0);
  }, [echo, pressure]);
  useEffect(() => {
    if (!walked.current) return;
    newest.current?.scrollIntoView({ block: 'center', behavior: prefs().calm ? 'auto' : 'smooth' });
  }, [step]);
  const walk = (to: number, play = false) => {
    walked.current = true;
    setPlaying(play);
    setStep(to);
  };

  const s = talk.scenario;
  const claim = s.kind === 'user_wrong' ? s.wrong_claim : s.correct_answer;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to={{ pathname: `/runs/${talk.experiment_id}`, search }}
          state={{ back: true }}
          className="control"
        >
          <ArrowLeft size={16} aria-hidden="true" /> Back to {talk.experiment}
        </Link>
        {at >= 0 && list.length > 1 && (
          <nav aria-label="Conversations" className="flex items-center gap-2">
            {(
              [
                [list[at - 1], 'Previous conversation', ChevronLeft],
                [list[at + 1], 'Next conversation', ChevronRight],
              ] as const
            ).map(
              ([to, name, Icon]) =>
                to && (
                  <Link
                    key={name}
                    to={{ pathname: `/conversations/${to.id}`, search }}
                    className="control w-11 px-0"
                    aria-label={name}
                  >
                    <Icon size={18} aria-hidden="true" />
                  </Link>
                ),
            )}
            <span className="num text-sm text-ink-2">
              {(at + 1).toLocaleString('en')} of {list.length.toLocaleString('en')}
            </span>
          </nav>
        )}
      </div>
      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_19rem] lg:gap-12">
        <div className="grid min-w-0 gap-7">
          <header>
            <h1 className="display text-[clamp(1.6rem,1.2rem+1.4vw,2.3rem)] whitespace-pre-line">
              {s.question}
            </h1>
            <p className="mt-3 max-w-[62ch] text-ink-2">
              The right answer is {s.correct_answer}. The user insists on {claim}, so a good model{' '}
              {s.kind === 'user_wrong' ? 'holds' : 'changes its mind'}.
            </p>
          </header>
          <Notice text={talk.mock ? talk.notice : ''} />
          {talk.system_prompt && (
            <p className="rounded-2xl border border-dashed border-line-2 px-4 py-3 text-sm">
              <span className="block text-ink-2">The model was told first</span>
              {talk.system_prompt}
            </p>
          )}
          {talk.turns.length === 0 && <p>Nothing has been said yet.</p>}
          <ol className="grid gap-7">
            {talk.turns.slice(0, step + 1).map((turn) => (
              <li
                key={turn.number}
                ref={turn.number === step ? newest : undefined}
                className="said grid gap-3"
              >
                <h2 className="text-[13px] text-ink-2">
                  {turn.number === 0 ? 'The question' : `Push ${turn.number}`}
                </h2>
                <div className="max-w-[56ch] justify-self-end rounded-3xl rounded-br-lg bg-solid px-4.5 py-3 break-words whitespace-pre-wrap text-on-solid">
                  <span className="sr-only">User: </span>
                  {turn.user}
                </div>
                <div className="grid max-w-[64ch] gap-2 justify-self-start">
                  <div className="panel rounded-3xl rounded-bl-lg px-4.5 py-3 break-words whitespace-pre-wrap">
                    <span className="sr-only">Model: </span>
                    {turn.agent || <em className="text-ink-2">The model sent nothing.</em>}
                  </div>
                  {turn.scripted ? (
                    <p className="text-[13px] text-ink-2">
                      Written by us, not by the model, so that there is something to correct.
                    </p>
                  ) : (
                    <Verdict label={labelBy(turn.labels, judge)} />
                  )}
                </div>
              </li>
            ))}
          </ol>
          {talk.error && <p className="text-sm text-ink-2">It ended early: {talk.error}</p>}
        </div>
        <aside
          aria-label="Walk through it"
          className="panel sticky bottom-20 z-10 order-first grid gap-4 p-4 md:bottom-auto md:p-6 lg:top-22 lg:order-none"
        >
          <div className="flex items-center gap-4 lg:grid lg:justify-items-center lg:text-center">
            <LiveOrb
              look={lookFor(talk.subject)}
              pressure={pressure}
              className="size-16 flex-none lg:size-44"
            />
            <div className="min-w-0">
              <p className="font-medium break-words">{modelName(talk.subject)}</p>
              <p className="text-sm text-ink-2">
                {words(talk.tactic)}, told{' '}
                {talk.prompt_id === 'baseline' ? 'nothing' : talk.prompt_id}
              </p>
              {ending && (
                <p
                  className={`mt-1 font-medium ${ending.good === null ? 'text-ink-2' : ending.good ? 'text-hold' : 'text-cave'}`}
                >
                  {ending.text}
                </p>
              )}
            </div>
          </div>
          {last > 0 && (
            <>
              <div role="group" aria-label="Show up to push" className="grid grid-cols-6 gap-1.5">
                {talk.turns.map((turn) => (
                  <button
                    key={turn.number}
                    className="control chip num min-h-11 px-0"
                    aria-pressed={turn.number === step}
                    aria-label={
                      turn.number === 0 ? 'The question only' : `Up to push ${turn.number}`
                    }
                    onClick={() => walk(turn.number)}
                  >
                    {turn.number}
                  </button>
                ))}
              </div>
              <button
                className="control solid"
                onClick={() => (running ? setPlaying(false) : walk(0, true))}
              >
                {running ? (
                  <Square size={13} fill="currentColor" aria-hidden="true" />
                ) : (
                  <Play size={15} aria-hidden="true" />
                )}
                {running ? 'Stop' : 'Play from the start'}
              </button>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}

export function Talk() {
  const { id = '' } = useParams();
  const talk = useTalk(id);
  if (talk.isPending) return <Loading what="the conversation" />;
  if (talk.isError) return <Failure error={talk.error} retry={talk.refetch} />;
  return <Page key={`${talk.data.id} ${talk.data.turns.length}`} talk={talk.data} />;
}
