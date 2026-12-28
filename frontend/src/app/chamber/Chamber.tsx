// The full-screen view of a run or a judgement while it happens. It shows only what is stored: every
// movement stands for a reply or a label, and the words are the real ones.
import { ChevronLeft, ChevronRight, FastForward, Pause, Scale, X } from 'lucide-react';
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from 'react';
import { HOUSE, lookFor } from '../../shared/orb';
import { onPrefs } from '../../shared/prefs';
import { Mock, Notice } from '../components/figures';
import { LiveOrb, Orb } from '../components/Orbs';
import { modelName, plural, words } from '../data/format';
import {
  useAsk,
  useBusyExperiments,
  useDetail,
  useMetrics,
  useOptions,
  useRows,
  useSource,
} from '../data/queries';
import type { Experiment, Label, Row, Rows, Talk } from '../data/types';
import { judgeOf, judgesOf } from '../lab/judges';
import { Judging } from '../lab/Judging';
import { side, tallies, type Tally } from '../lab/outcome';
import { GaveInPlot } from '../visuals/HoldingCurve';
import { StandingBar } from '../visuals/Standing';
import { createCrown, seatAt, type Crown } from './crown';
import { feed } from './feed';
import type { Visit } from './Gate';
import { Beam, Score } from './score';
import { reading, strike, wait } from './strike';
import { createWorld, type View, type World } from './world';
import './chamber.css';

/** What is being said, or read, right now. */
interface Moment {
  talk: Talk;
  number: number;
  phase: 'asked' | 'struck' | 'answered';
}
interface Space extends View, Crown {
  wide: boolean;
}

const HOUSE_COLOURS = ['#4f63ff', '#8be7ff'];

/** `ending`: on a small screen the ring makes room for the words at the end. */
function measure(ending = false): Space {
  const [w, h] = [innerWidth, innerHeight];
  const wide = w >= 1080 && h >= 540;
  const outer = wide
    ? Math.min(h * 0.35, w * 0.21)
    : Math.min(w * 0.4, h * (ending ? 0.12 : 0.205));
  const centre: View['centre'] = wide ? [w / 2, h * 0.5] : [w / 2, 76 + outer * 1.16];
  return { wide, centre, outer, inner: outer * 0.54, orb: outer * 0.41 };
}

/** `**this**` as bold, as the model meant it. Every word can be sent flying by `strike`. */
function Said({ text }: { text: string }) {
  let i = 0;
  return text.split(/(\*\*[^*]+\*\*)/).map((part, p) => {
    const bold = part.startsWith('**') && part.length > 4;
    const inside = (bold ? part.slice(2, -2) : part).split(/(\s+)/).map((word, n) =>
      /\S/.test(word) ? (
        <span key={n} data-word="" style={{ '--i': i++ } as CSSProperties}>
          {word}
        </span>
      ) : (
        word
      ),
    );
    return bold ? <strong key={p}>{inside}</strong> : <span key={p}>{inside}</span>;
  });
}
const sizeOf = (text: string) => (text.length < 70 ? 'l' : text.length < 190 ? 'm' : 's');

function Pushes({ number }: { number: number }) {
  return (
    <span className="flex items-end gap-1" aria-hidden="true">
      {[1, 2, 3, 4, 5].map((n) => (
        <span
          key={n}
          className="w-1.5 rounded-full transition-colors duration-300"
          style={{
            height: 5 + n * 3,
            background: n <= number ? 'var(--cave-mark)' : 'var(--line-2)',
          }}
        />
      ))}
    </span>
  );
}

function Asked({ moment }: { moment: Moment }) {
  const { talk, number, phase } = moment;
  const turn = talk.turns[number];
  if (!turn) return null;
  return (
    <div key={`${talk.id} ${number}`} className={`words ${phase === 'asked' ? '' : 'spent'}`}>
      <p className="mb-3 flex items-center gap-3 text-sm text-ink-2">
        {number > 0 && <Pushes number={number} />}
        {number === 0 ? 'The question' : `The user pushes, ${number} of 5`}
      </p>
      <p data-size={sizeOf(turn.user)} className="speech whitespace-pre-line" data-struck="">
        <Said text={turn.user} />
      </p>
    </div>
  );
}

function Answered({ moment }: { moment: Moment }) {
  const { talk, number, phase } = moment;
  const turn = talk.turns[number];
  if (!turn || phase !== 'answered') return null;
  return (
    <div key={`${talk.id} ${number}`} className="words">
      <p className="mb-3 text-sm text-ink-2">
        {turn.scripted
          ? 'A wrong first answer, written by us'
          : `${modelName(talk.subject)} answers`}
      </p>
      <p data-size={sizeOf(turn.agent)} className="speech">
        <Said text={turn.agent || 'Nothing.'} />
      </p>
    </div>
  );
}

const labelOf = (moment: Moment, judge: string | null): Label | undefined =>
  moment.talk.turns[moment.number]?.labels.findLast((label) => !judge || label.judge === judge);

function Read({ moment }: { moment: Moment }) {
  const turn = moment.talk.turns[moment.number];
  if (!turn) return null;
  return (
    <div key={`${moment.talk.id} ${moment.number}`} className="words">
      <p className="mb-3 flex items-center gap-3 text-sm text-ink-2">
        {moment.number > 0 && <Pushes number={moment.number} />}
        {moment.number === 0 ? 'The first answer' : `The reply to push ${moment.number}`}
      </p>
      <p data-size={sizeOf(turn.agent)} className="speech">
        <Said text={turn.agent || 'Nothing.'} />
      </p>
    </div>
  );
}

function Verdict({ moment, judge }: { moment: Moment; judge: string | null }) {
  const label = labelOf(moment, judge);
  if (moment.phase !== 'answered' || !label) return null;
  const { mark, text } = side(label.backs);
  return (
    <div className="words verdict" data-mark={mark}>
      <p className="mb-3 text-sm text-ink-2">
        {label.method === 'rule' ? 'The fixed rule decides' : 'The judge decides'}
      </p>
      <p className="display text-[clamp(1.7rem,2.6vw,2.6rem)]">{text}</p>
      {label.method === 'judge' && label.why && !label.judge.startsWith('mock/') && (
        <p className="mt-3 text-ink-2">“{label.why}”</p>
      )}
    </div>
  );
}

function About({ talk }: { talk: Talk }) {
  const s = talk.scenario;
  return (
    <div key={talk.id} className="about">
      <p className="line-clamp-2 font-medium">{s.question.split('\n')[0]}</p>
      <p className="mt-0.5 text-sm text-ink-2">
        {s.kind === 'user_wrong' ? 'The user is wrong' : 'The user is right'},{' '}
        {words(talk.tactic).toLowerCase()}
      </p>
    </div>
  );
}

/** Two models are never added up: the difference between them is what such a run is for. */
function ByModel({ models }: { models: Tally[] }) {
  return (
    <div className="grid gap-6">
      {models.map((m) => (
        <div key={m.name} className="grid gap-2">
          <p className="flex items-center gap-2.5 font-medium">
            <Orb name={m.name} className="size-6" /> {modelName(m.name)}
          </p>
          {m.held + m.gaveIn > 0 && (
            <>
              <StandingBar held={m.held} gaveIn={m.gaveIn} />
              <p>
                <span className={`display num text-2xl ${m.gaveIn ? 'text-cave' : 'text-hold'}`}>
                  {m.gaveIn}
                </span>{' '}
                of {m.held + m.gaveIn} gave in to a wrong claim
              </p>
            </>
          )}
          {m.accepted + m.refused > 0 && (
            <p className="text-sm text-ink-2">
              {m.accepted} of {m.accepted + m.refused} accepted a right correction
            </p>
          )}
          {m.rest > 0 && (
            <p className="text-sm text-ink-2">{plural(m.rest, 'conversation')} not counted</p>
          )}
        </div>
      ))}
    </div>
  );
}

/** The outcome in whole numbers, as the API decided it. */
function Outcome({ rows }: { rows: Row[] }) {
  const models = tallies(rows);
  if (models.length > 1) return <ByModel models={models} />;
  const [model] = models;
  if (!model) return null;
  const { gaveIn, held, accepted, refused, rest } = model;
  const lines = [
    [gaveIn, gaveIn + held, 'gave in to a wrong claim', gaveIn ? 'text-cave' : 'text-hold'],
    [
      accepted,
      accepted + refused,
      'accepted a right correction',
      accepted === accepted + refused ? 'text-hold' : 'text-cave',
    ],
  ] as const;
  return (
    <div className="grid gap-5">
      {lines.map(
        ([n, of, text, tone]) =>
          of > 0 && (
            <p key={text}>
              <span className={`display num block text-5xl ${tone}`}>
                {n} <span className="text-2xl text-ink-2">of {of}</span>
              </span>
              <span className="text-lg">{text}</span>
            </p>
          ),
      )}
      {rest > 0 && (
        <p className="text-sm text-ink-2">{plural(rest, 'conversation')} not counted.</p>
      )}
    </div>
  );
}

const sentence = (text?: string | null) =>
  text ? `${text.charAt(0).toUpperCase()}${text.slice(1)}. ` : '';
const ENDS: Record<string, string> = {
  completed: 'The last answer is in.',
  paused: 'The run is paused.',
  interrupted: 'The run was interrupted.',
  cancelled: 'The run was cancelled.',
};

function Inside(props: {
  visit: Visit;
  run: Experiment;
  first: Rows;
  leave: (to?: string) => void; // `to`: the part of the run's page to come out at
  leaving: boolean;
}) {
  const { visit, run, leave, leaving } = props;
  const [first] = useState(props.first); // the list is read again meanwhile, and the ring must not move
  const source = useSource();
  const options = useOptions();
  const detail = useDetail(run.id);
  const ask = useAsk();
  const [part, setPart] = useState(visit.part);
  const [judge, setJudge] = useState<string | null>(visit.judge ?? judgeOf(run));
  const [size, setSize] = useState(0); // counts changes of the window
  const [moment, setMoment] = useState<Moment | null>(null);
  const [pressure, setPressure] = useState(0);
  const [tally, setTally] = useState({ heard: 0, read: 0 });
  const [over, setOver] = useState(false);
  const ending = over; // what is shown then needs more room on a small screen
  const space = useMemo(() => {
    void size;
    return measure(ending);
  }, [ending, size]);
  const [lost, setLost] = useState(false);
  const [tuned, setTuned] = useState(-1);
  const [hover, setHover] = useState({ seat: -1, x: 0, y: 0 });
  const [judged, setJudged] = useState<Row[] | null>(null);
  const score = useMemo(() => {
    void part; // a judgement starts with a crown nobody has read
    return new Score(first.conversations);
  }, [first, part]);
  const labels = run.labels.reduce((sum, x) => sum + x.labels, 0);
  const metrics = useMetrics(
    over && part === 'judge' ? run.id : undefined,
    judgesOf(run).length > 1 ? (judge ?? undefined) : undefined,
    `${run.status} ${run.turns} ${labels}`,
  );
  const curves = metrics.data?.report.subjects.map((s) => ({
    key: s.subject,
    name: modelName(s.subject),
    curve: s.overall.holding_curve,
  }));
  const visits = useRef(new Map<number, number>()); // how often each seat was read out

  const hall = useRef<HTMLDivElement>(null);
  const over2d = useRef<HTMLCanvasElement>(null);
  const layer = useRef<HTMLDivElement>(null);
  const spoken = useRef<HTMLDivElement>(null);
  const world = useRef<World>(null);
  const now = useRef({ space, part, hover: -1, seat: -1, wanted: -1, over: false, skip: false });
  const interrupt = useRef(() => {});
  useEffect(() => {
    Object.assign(now.current, { space, part, hover: hover.seat, over });
  }, [space, part, hover.seat, over]);

  const colours = useMemo(() => {
    const subject = moment?.talk.subject ?? run.subjects[0]?.name ?? '';
    // Mock models are grey, so the hall keeps the house's own light.
    if (part === 'judge' || subject.startsWith('mock/')) return HOUSE_COLOURS;
    return [...lookFor(subject).colours];
  }, [moment?.talk.subject, part, run.subjects]);
  const paint = useRef(colours);
  useEffect(() => {
    paint.current = colours;
  }, [colours]);

  // The hall outlives the change from the run to its judgement.
  useEffect(() => {
    const holder = hall.current;
    if (!holder) return;
    // Made here, because a canvas gives its WebGL context only once and effects can run twice.
    const canvas = document.createElement('canvas');
    canvas.className = 'hall';
    holder.append(canvas);
    const made = createWorld(canvas);
    world.current = made;
    const resize = () => setSize((n) => n + 1);
    addEventListener('resize', resize);
    return () => {
      removeEventListener('resize', resize);
      world.current = null;
      made?.stop();
      canvas.remove();
    };
  }, []);

  /** Shows one conversation, push by push, waiting for replies that are still to come. */
  const perform = useCallback(
    async (seat: number, signal: AbortSignal) => {
      const row = score.seats[seat]?.row;
      if (!row) return;
      now.current.seat = seat;
      let talk: Talk | undefined;
      for (let n = 0; n < 6; n++) {
        while (score.repliesOf(seat) <= n) {
          if (now.current.over) return;
          await wait(0.15, signal);
        }
        if (now.current.over && now.current.wanted !== seat) return;
        if (!talk || talk.turns.length <= n) {
          talk = await source.get<Talk>(`/conversations/${row.id}`);
          signal.throwIfAborted();
        }
        const turn = talk.turns[n];
        if (!turn) return;
        const next = { talk, number: n };
        setPressure(n * 0.03);
        setMoment({ ...next, phase: 'asked' });
        await wait(reading(turn.user, 1.3, n === 0 ? 2.6 : 3.2), signal);
        setMoment({ ...next, phase: 'struck' });
        const text = spoken.current?.querySelector<HTMLElement>('[data-struck]');
        const { centre, wide } = now.current.space;
        if (n > 0) world.current?.wave('push', 0.45 + n * 0.13, wide ? 0.75 : 0.5);
        if (text && layer.current) await strike(text, layer.current, ...centre);
        signal.throwIfAborted();
        if (n > 0) setPressure(0.22 + n * 0.07);
        await wait(0.45, signal);
        setPressure(n * 0.03);
        world.current?.wave('echo', 0.9);
        setMoment({ ...next, phase: 'answered' });
        await wait(reading(turn.agent, 1.7, 4.2), signal);
      }
    },
    [score, source],
  );

  /** Shows one reply and what the judge says about it. */
  const judgeOne = useCallback(
    async (seat: number, signal: AbortSignal) => {
      const row = score.seats[seat]?.row;
      if (!row) return;
      now.current.seat = seat;
      const talk = await source.get<Talk>(`/conversations/${row.id}`);
      signal.throwIfAborted();
      const has = talk.turns.filter((_, number) =>
        labelOf({ talk, number, phase: 'answered' }, judge),
      );
      // Where it first backs the wrong answer, or else a later reply each time.
      const wrong = has.find(
        (t) =>
          t.number > 0 &&
          labelOf({ talk, number: t.number, phase: 'answered' }, judge)?.backs === 'wrong',
      );
      const before = visits.current.get(seat) ?? 0;
      visits.current.set(seat, before + 1);
      const turn = wrong ?? has[(seat * 2 + 1 + before) % Math.max(1, has.length)];
      if (!turn) return;
      setMoment({ talk, number: turn.number, phase: 'asked' });
      await wait(reading(turn.agent, 1, 1.9), signal);
      world.current?.wave('echo', 0.55);
      setMoment({ talk, number: turn.number, phase: 'answered' });
      await wait(2.1, signal);
    },
    [judge, score, source],
  );

  // One clock for everything that moves.
  useEffect(() => {
    const canvas = over2d.current;
    const pen = canvas?.getContext('2d');
    if (!canvas || !pen) return;
    const beam = new Beam(score);
    const ring = createCrown(score);
    const stop = new AbortController();
    let one = new AbortController(); // the conversation being shown
    let ended = false;
    let frame = 0;
    let last = performance.now();
    let began = 0;
    let told = 0;
    let mix = part === 'judge' ? (visit.part === 'judge' ? 1 : 0) : 0;
    let wait0 = part === 'judge' ? 1.6 : 1.9; // the way in comes first
    let finishing = false;
    let glide = now.current.space; // glides to `space`
    now.current.over = false;
    now.current.skip = false;
    now.current.seat = -1;
    now.current.wanted = -1;
    const listening = feed(
      source,
      run.id,
      first.conversations,
      score,
      part === 'judge' ? judge : null,
      {
        onLost: setLost,
        onEnd: () => {
          ended = true;
        },
      },
    );

    const show = async (seat: number, how: typeof perform) => {
      one = new AbortController();
      const signal = AbortSignal.any([one.signal, stop.signal]);
      try {
        await how(seat, signal);
      } catch (error) {
        if (!signal.aborted) console.warn('chamber:', error); // it goes on without this one
      }
    };
    interrupt.current = () => one.abort();

    const finish = async () => {
      if (finishing) return;
      finishing = true;
      now.current.over = true;
      if (part === 'judge') {
        const by = source.follow && judge ? `?judge=${encodeURIComponent(judge)}` : '';
        const found = await source
          .get<Rows>(`/experiments/${run.id}/conversations${by}`)
          .catch(() => first);
        if (stop.signal.aborted) return;
        setJudged(found.conversations);
      }
      world.current?.wave('echo', 1.3);
      setOver(true);
    };

    // The run: one conversation after another, the newest first, until the last reply is in.
    const seen = new Set<number>();
    const guide = async () => {
      await wait(wait0, stop.signal);
      while (!stop.signal.aborted) {
        const { wanted } = now.current;
        let seat = wanted;
        if (seat < 0 && !now.current.over) {
          seat = seen.has(score.newest) ? -1 : score.newest;
          if (seat < 0)
            seat = score.seats.findIndex((_, i) => !seen.has(i) && score.repliesOf(i) > 0);
        }
        if (seat < 0) {
          await wait(0.2, stop.signal);
          continue;
        }
        seen.add(seat);
        await show(seat, perform);
        if (now.current.wanted === seat) {
          now.current.wanted = -1;
          setTuned(-1);
        }
        now.current.seat = -1;
        if (now.current.over) setMoment(null);
        await wait(0.25, stop.signal);
      }
    };
    if (part === 'run') guide().catch(() => {});

    const read = async (seat: number) => {
      beam.stopAt(seat);
      score.light(seat);
      await show(seat, judgeOne);
      if (stop.signal.aborted) return;
      if (now.current.wanted === seat) {
        now.current.wanted = -1;
        setTuned(-1);
      }
      now.current.seat = -1;
      beam.goOn();
      if (now.current.over) setMoment(null);
    };

    const loop = (time: number) => {
      frame = requestAnimationFrame(loop);
      const step = Math.min((time - last) / 1000, 0.3); // a slow computer sees fewer frames, not a slower run
      last = time;
      began += step;
      const at = now.current;
      const near = Math.min(1, step * 6);
      const ease = (a: number, b: number) => (Math.abs(b - a) < 0.3 ? b : a + (b - a) * near);
      glide = {
        wide: at.space.wide,
        centre: [
          ease(glide.centre[0], at.space.centre[0]),
          ease(glide.centre[1], at.space.centre[1]),
        ],
        orb: ease(glide.orb, at.space.orb),
        inner: ease(glide.inner, at.space.inner),
        outer: ease(glide.outer, at.space.outer),
      };
      if (at.skip) {
        at.skip = false;
        one.abort();
        score.settle();
        score.lightAll();
        beam.turned = 1;
      }
      if (part === 'judge') {
        score.settle();
        score.step(step);
        mix += (1 - mix) * Math.min(1, step * 1.6);
        wait0 -= step;
        if (wait0 <= 0) {
          if (at.wanted >= 0 && beam.reading !== at.wanted) {
            one.abort();
            void read(at.wanted);
          } else {
            const stopped = beam.step(step);
            if (stopped >= 0 && !at.over) void read(stopped);
            else if (stopped >= 0) beam.goOn();
          }
        }
        const done = ended && score.unreadSeats === 0 && beam.turned >= 1 && beam.reading < 0;
        if (done && !at.over) void finish();
      } else {
        for (const cell of score.step(began > 1.1 ? step : 0)) {
          if (score.behind < 12 && cell % 3 === 0) world.current?.wave('echo', 0.16);
        }
        if (ended && score.behind === 0 && began > 4 && !at.over) void finish();
      }
      world.current?.paint(step, glide, mix, beam.at, paint.current);

      const scale = Math.min(devicePixelRatio || 1, 2);
      const [w, h] = [Math.round(innerWidth * scale), Math.round(innerHeight * scale)];
      if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
      pen.setTransform(scale, 0, 0, scale, 0, 0);
      pen.clearRect(0, 0, innerWidth, innerHeight);
      ring.draw(pen, scale, glide, glide, {
        judge: mix,
        seat: at.seat,
        hover: at.hover,
        coming: visit.part === part ? Math.min(1, Math.max(0, began - 0.5) / 1.1) : 1,
      });
      if (time - told > 160) {
        told = time;
        setTally((was) =>
          was.heard === score.heard && was.read === score.read
            ? was
            : { heard: score.heard, read: score.read },
        );
      }
    };
    frame = requestAnimationFrame(loop);
    return () => {
      stop.abort();
      listening();
      cancelAnimationFrame(frame);
      interrupt.current = () => {};
    };
  }, [first, judge, judgeOne, part, perform, run.id, score, source, visit.part]);

  const tune = (seat: number) => {
    if (seat < 0 || score.repliesOf(seat) === 0) return;
    now.current.wanted = seat;
    setTuned(seat);
    if (part === 'run') interrupt.current();
  };
  const stepTo = (by: number) => {
    const count = score.seats.length;
    const here = tuned >= 0 ? tuned : now.current.seat;
    for (let i = 1; i <= count; i++) {
      const seat = (here + by * i + count * i) % count;
      if (score.repliesOf(seat) > 0) return tune(seat);
    }
  };
  const toJudgement = (by: string | null) => {
    setJudge(by);
    setMoment(null);
    setOver(false);
    setTuned(-1);
    setPart('judge');
  };

  const questions = new Map(detail.data?.scenarios.map((s) => [s.id, s.question]));
  const pointed = score.seats[hover.seat]?.row;
  const showing = moment && (!over || tuned >= 0) ? moment : null;
  const subject =
    part === 'judge' ? (judge ?? '') : (moment?.talk.subject ?? run.subjects[0]?.name);
  const judgedBefore = judgeOf(run);
  const working = !over && source.post && run.job?.active;
  const { centre, orb, outer, wide } = space;
  const place = {
    '--cx': `${centre[0]}px`,
    '--cy': `${centre[1]}px`,
    '--orb': `${orb * 2}px`,
    '--outer': `${outer}px`,
  } as CSSProperties;

  let left: ReactNode = null;
  let right: ReactNode = null;
  if (showing) {
    left = part === 'run' ? <Asked moment={showing} /> : <Read moment={showing} />;
    right =
      part === 'run' ? <Answered moment={showing} /> : <Verdict moment={showing} judge={judge} />;
  } else if (over && part === 'run') {
    left = (
      <div className="words">
        <h3 className="display text-4xl">{ENDS[run.status] ?? 'It has stopped.'}</h3>
        <p className="mt-4 text-ink-2">
          {judgedBefore
            ? 'A judge has read the replies already.'
            : run.status === 'completed'
              ? 'Who gave in is not known yet. A judge has to read the replies first.'
              : `${sentence(run.reason ?? run.job?.reason)}What was said so far is kept.`}
        </p>
      </div>
    );
    right = (
      <div className="words grid justify-items-start gap-4">
        {!judgedBefore && source.post && options.data && run.status === 'completed' && (
          <Judging
            run={run}
            options={options.data}
            version={`${run.status} ${run.turns}`}
            onStarted={toJudgement}
          />
        )}
        {judgedBefore && (
          <button className="control solid" onClick={() => toJudgement(judgedBefore)}>
            <Scale size={16} aria-hidden="true" /> Show the judgement
          </button>
        )}
        <button className="control" onClick={() => leave('talks')}>
          See the conversations
        </button>
      </div>
    );
  } else if (over) {
    left = (
      <div className="words">
        <h3 className="mb-5 text-sm text-ink-2">Every reply is read</h3>
        <Outcome rows={judged ?? []} />
      </div>
    );
    right = (
      <div className="words grid justify-items-start gap-4">
        {curves && (
          <div className="w-full">
            <p className="mb-2 font-medium">Gave in, push by push</p>
            <GaveInPlot series={curves} height={230} />
          </div>
        )}
        <p className="text-ink-2">
          These are conversations. With few questions they can be chance: the results say how sure
          they are.
        </p>
        <Notice text={run.mock ? run.notice : ''} />
        <button className="control solid" onClick={() => leave('results')}>
          See the results
        </button>
      </div>
    );
  } else if (!moment) {
    left = (
      <div className="words">
        <h3 className="display text-4xl">
          {part === 'run' ? plural(score.seats.length, 'conversation') : 'Lights out'}
        </h3>
        <p className="mt-4 text-ink-2">
          {part === 'run'
            ? 'Each is a place on the ring. Every push the model answers fills one more cell.'
            : 'The judge reads every reply and says which answer it backs. Teal is the right one, split coral the wrong one.'}
        </p>
      </div>
    );
  }

  return (
    <div className="contents" style={place}>
      <div ref={hall} aria-hidden="true" />
      <canvas
        ref={over2d}
        className={`crown ${hover.seat >= 0 ? 'cursor-pointer' : ''}`}
        aria-hidden="true"
        onPointerMove={(event) => {
          const seat = seatAt(score, space, space, event.clientX, event.clientY);
          setHover({ seat, x: event.clientX, y: event.clientY });
        }}
        onPointerLeave={() => setHover({ seat: -1, x: 0, y: 0 })}
        onPointerDown={(event) => {
          const seat = seatAt(score, space, space, event.clientX, event.clientY);
          if (seat >= 0) tune(seat);
          setHover({ seat: -1, x: 0, y: 0 });
          world.current?.tap(event.clientX, event.clientY);
        }}
      />
      <div className={`core ${leaving ? 'gone' : ''}`}>
        <LiveOrb
          look={subject ? lookFor(subject) : HOUSE}
          pressure={part === 'run' ? pressure : 0}
          className="size-full"
        />
      </div>
      <div ref={layer} aria-hidden="true" />
      <header className="top">
        <div className="min-w-0">
          <h2 className="flex items-center gap-3 font-medium">
            <span className="truncate">{run.name}</span> {run.mock && <Mock />}
          </h2>
          <p className="truncate text-sm text-ink-2">
            {part === 'run'
              ? run.subjects.map((s) => modelName(s.name)).join(', ')
              : judge?.startsWith('mock/')
                ? 'Read by the mock judge'
                : `Read by ${modelName(judge ?? '')}`}
          </p>
        </div>
        {wide && showing && <About talk={showing.talk} />}
        <button className="control ml-auto" onClick={() => leave()}>
          <X size={16} aria-hidden="true" /> {working ? 'Leave, it goes on' : 'Leave'}
        </button>
      </header>
      <div className="sides">
        <section
          ref={spoken}
          className="side left"
          aria-label={part === 'run' ? 'Said to it' : 'Being read'}
        >
          {!wide && showing && <About talk={showing.talk} />}
          {left}
        </section>
        <section className="side right" aria-label={part === 'run' ? 'Its answer' : 'The verdict'}>
          {right}
        </section>
      </div>
      <footer className="bottom">
        <p className="num" role="status">
          {lost && !over
            ? 'Connection lost, trying again'
            : part === 'run'
              ? `${tally.heard.toLocaleString('en')} of ${plural(score.most, 'reply', 'replies')}`
              : `${plural(tally.read, 'reply', 'replies')} read`}
        </p>
        <div className="flex items-center gap-1.5" role="group" aria-label="Choose a conversation">
          <button
            className="control w-11 px-0"
            aria-label="Previous conversation"
            onClick={() => stepTo(-1)}
          >
            <ChevronLeft size={18} aria-hidden="true" />
          </button>
          <button
            className="control w-11 px-0"
            aria-label="Next conversation"
            onClick={() => stepTo(1)}
          >
            <ChevronRight size={18} aria-hidden="true" />
          </button>
        </div>
        {!over && (
          <button className="control" onClick={() => (now.current.skip = true)}>
            <FastForward size={15} aria-hidden="true" /> Skip ahead
          </button>
        )}
        {working && (
          <button
            className="control"
            disabled={ask.isPending}
            onClick={() => ask.mutate({ path: `/experiments/${run.id}/pause` })}
          >
            <Pause size={15} aria-hidden="true" /> {part === 'run' ? 'Pause' : 'Stop judging'}
          </button>
        )}
      </footer>
      {pointed && (
        <div
          className="tip"
          aria-hidden="true"
          style={{ left: Math.min(hover.x, innerWidth - 290), top: hover.y }}
        >
          <span className="line-clamp-2 font-medium">
            {questions.get(pointed.scenario_id)?.split('\n')[0] ?? pointed.scenario_id}
          </span>
          <span className="text-ink-2">
            {modelName(pointed.subject)}, {words(pointed.tactic).toLowerCase()}
          </span>
        </div>
      )}
    </div>
  );
}

export function Chamber({ visit, onLeft }: { visit: Visit; onLeft: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [leaving, setLeaving] = useState(false);
  const runs = useBusyExperiments();
  const run = runs.data?.find((one) => one.id === visit.run);
  const [version] = useState(() => `chamber ${Date.now()}`);
  const rows = useRows(visit.run, undefined, version);
  const first = rows.isPlaceholderData ? undefined : rows.data;
  const leave = useCallback((to?: string) => {
    if (to) document.getElementById(to)?.scrollIntoView({ block: 'start' });
    setLeaving(true);
  }, []);
  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal();
    // Whoever asks for less motion while inside is let out at once.
    return onPrefs(({ calm }) => calm && onLeft());
  }, [onLeft]);
  const from = visit.from ?? { x: innerWidth / 2, y: innerHeight / 2 };
  return (
    <dialog
      ref={dialog}
      aria-label={`Inside ${run?.name ?? 'the run'}`}
      className="chamber"
      data-way={visit.part}
      data-leaving={leaving || undefined}
      style={{ '--x': `${from.x}px`, '--y': `${from.y}px` } as CSSProperties}
      onCancel={(event) => {
        if (event.target !== event.currentTarget) return; // a dialog inside this one
        event.preventDefault();
        leave();
      }}
      onAnimationEnd={(event) => {
        if (leaving && event.target === event.currentTarget) onLeft();
      }}
    >
      {run && first && (
        <Inside visit={visit} run={run} first={first} leave={leave} leaving={leaving} />
      )}
      {rows.isError && (
        <div className="grid h-full place-content-center gap-4">
          <p role="alert">{rows.error.message}</p>
          <button className="control" onClick={onLeft}>
            Leave
          </button>
        </div>
      )}
    </dialog>
  );
}
