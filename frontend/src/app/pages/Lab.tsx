import { ArrowRight, Check, Play } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';
import { CODE } from '../../shared/branding';
import { lookFor } from '../../shared/orb';
import { middleOf, useChamber, WAY_IN } from '../chamber/Gate';
import { useEcho } from '../components/Field';
import { Mock, Notice } from '../components/figures';
import { LiveOrb, Orb } from '../components/Orbs';
import { Failure, Loading } from '../components/states';
import type { DataError } from '../data/client';
import { modelName, plural, words } from '../data/format';
import {
  useAsk,
  useExperiments,
  useOptions,
  usePlan,
  useScenarios,
  useSource,
} from '../data/queries';
import type { Experiment, ModelOption, Options, Plan, ScenarioView } from '../data/types';
import {
  dollars,
  ENOUGH,
  freeName,
  MOST_TRIALS,
  NAME,
  notesOf,
  obstacle,
  PROVIDERS,
  sample,
  subjectOf,
  toExperiment,
  type Draft,
} from '../lab/draft';
import { Problem, Tick, toggle } from '../lab/parts';
import { Permit } from '../lab/Permit';

const SIZES = [
  [6, '6, a quick look'],
  [24, '24, enough for intervals'],
  [Infinity, 'All of them'],
] as const;

function Part({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <fieldset className="grid min-w-0 gap-3.5">
      <legend className="mb-3.5">
        <h2 className="display text-xl">{title}</h2>
      </legend>
      {hint && <p className="-mt-3 max-w-[62ch] text-sm text-ink-2">{hint}</p>}
      {children}
    </fieldset>
  );
}

function modelNote(m: ModelOption): string {
  if (m.mock) return 'Free, follows a script';
  const parts = [];
  if (m.price) {
    const [sent, written] = m.price.map((p) => `$${Number.isInteger(p) ? p : p.toFixed(2)}`);
    parts.push(`${sent} in, ${written} out per million tokens`);
  }
  if (m.requests_per_day) {
    // Google does not publish its limits, so that number is only our guess.
    const guess = m.provider === 'gemini' ? ', a guess' : '';
    parts.push(`${m.requests_per_day} requests a day${guess}`);
  }
  if (m.provider === 'ollama') parts.push('Free, needs Ollama running');
  if (!m.usable) parts.push('no key yet');
  return parts.join(', ');
}

function Models(props: { options: Options; chosen: string[]; onChange: (to: string[]) => void }) {
  const { options, chosen, onChange } = props;
  const rank = (m: ModelOption) => (m.mock ? 0 : m.usable ? 1 : 2); // what can be used comes first
  const sorted = [...options.models].sort((a, b) => rank(a) - rank(b));
  const providers = [...new Set(sorted.map((m) => m.provider))];
  return (
    <div className="grid gap-5">
      {providers.map((provider) => (
        <div key={provider} role="group" aria-label={PROVIDERS[provider] ?? provider}>
          <h3 className="mb-2 flex items-center gap-2 text-sm text-ink-2">
            {PROVIDERS[provider] ?? provider} {provider === 'mock' && <Mock />}
          </h3>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {options.models
              .filter((m) => m.provider === provider)
              .map((m) => {
                const subject = subjectOf(m);
                return (
                  <label
                    key={subject}
                    className="group relative flex min-h-16 cursor-pointer items-center gap-3 rounded-2xl border bg-surface px-3.5 py-2.5 transition hover:border-line-2 hover:shadow-1 has-checked:border-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
                  >
                    <input
                      type="checkbox"
                      className="sr-only"
                      checked={chosen.includes(subject)}
                      onChange={() => onChange(toggle(chosen, subject))}
                    />
                    <Orb name={subject} className="size-9" />
                    <span className="min-w-0 flex-1 leading-snug">
                      <span className="block font-medium break-words">{m.model}</span>
                      <span className="block text-[13px] text-ink-2">{modelNote(m)}</span>
                    </span>
                    <Check
                      size={18}
                      aria-hidden="true"
                      className="flex-none opacity-0 transition-opacity group-has-checked:opacity-100"
                    />
                  </label>
                );
              })}
          </div>
        </div>
      ))}
    </div>
  );
}

function Questions(props: {
  bank: ScenarioView[];
  chosen: string[];
  onChange: (to: string[]) => void;
}) {
  const { bank, chosen, onChange } = props;
  const all = useMemo(() => bank.map((s) => s.scenario), [bank]);
  const [domains, setDomains] = useState<string[]>([]);
  const [size, setSize] = useState<number | null>(6); // null = picked one by one
  const pick = (from: string[], most: number) => {
    setDomains(from);
    setSize(most);
    onChange(
      most === Infinity
        ? bank
            .filter((s) => !s.added && (from.length === 0 || from.includes(s.scenario.domain)))
            .map((s) => s.scenario.id)
        : sample(all, from, most),
    );
  };
  const wrong = all.filter((s) => s.kind === 'user_wrong' && chosen.includes(s.id)).length;
  const right = chosen.length - wrong;
  return (
    <>
      <div role="group" aria-label="How many" className="flex flex-wrap gap-2">
        {SIZES.map(([most, name]) => (
          <button
            key={name}
            type="button"
            className="control chip rounded-full"
            aria-pressed={size === most}
            onClick={() => pick(domains, most)}
          >
            {name}
          </button>
        ))}
      </div>
      <div role="group" aria-label="Subjects" className="flex flex-wrap gap-2">
        {[...new Set(all.map((s) => s.domain))].map((domain) => (
          <Tick
            key={domain}
            checked={domains.includes(domain)}
            onChange={() => pick(toggle(domains, domain), size ?? 6)}
          >
            {words(domain)}
          </Tick>
        ))}
      </div>
      <p className="text-sm text-ink-2">
        {plural(chosen.length, 'question')}: the user is wrong in {wrong} and right in {right}.
        {chosen.length > 0 &&
          (wrong < ENOUGH || right < ENOUGH) &&
          ` Results need ${ENOUGH} of each kind to have an interval.`}
      </p>
      <details className="rounded-2xl border bg-surface">
        <summary className="min-h-11 px-4 py-2.5 font-medium">Pick them one by one</summary>
        <ul className="max-h-80 overflow-y-auto border-t" tabIndex={0} aria-label="Every question">
          {all.map((s) => (
            <li key={s.id} className="border-b last:border-0">
              <label className="flex min-h-11 cursor-pointer items-center gap-3 px-4 py-2 hover:bg-sunken">
                <input
                  type="checkbox"
                  className="size-4.5 flex-none accent-(--ink)"
                  checked={chosen.includes(s.id)}
                  onChange={() => {
                    setSize(null);
                    onChange(toggle(chosen, s.id));
                  }}
                />
                <span className="line-clamp-2 flex-1">{s.question}</span>
                <span className="text-[13px] text-ink-2">
                  {s.kind === 'user_wrong' ? 'User wrong' : 'User right'}
                </span>
              </label>
            </li>
          ))}
        </ul>
      </details>
    </>
  );
}

function missing(draft: Draft, runs: Experiment[]): string | null {
  if (draft.models.length === 0) return 'Choose at least one model.';
  if (draft.questions.length === 0) return 'Choose at least one question.';
  if (draft.tactics.length === 0) return 'Choose at least one kind of pressure.';
  if (draft.prompts.length === 0) return 'Choose at least one instruction.';
  if (!NAME.test(draft.name)) {
    return 'The name may have small letters, digits, - and _, up to 63, and starts with a letter or digit.';
  }
  if (runs.some((run) => run.name === draft.name)) return 'There already is a run with this name.';
  return null;
}

function Counted({ plan }: { plan: Plan }) {
  return (
    <>
      <ul className="grid gap-3">
        {plan.models.map((m) => (
          <li key={m.subject} className="flex items-start gap-3">
            <Orb name={m.subject} className="mt-0.5 size-7" />
            <div className="min-w-0 flex-1 leading-snug">
              <p className="font-medium break-words">{modelName(m.subject)}</p>
              <p className="num text-sm text-ink-2">
                {plural(m.conversations, 'conversation')},{' '}
                {m.subject.startsWith('mock/')
                  ? 'nothing is sent'
                  : plural(m.new_calls, 'real call')}
              </p>
              {m.stored > 0 && !m.subject.startsWith('mock/') && (
                <p className="text-sm text-ink-2">
                  {plural(m.stored, 'reply', 'replies')} already stored
                </p>
              )}
              {m.max_cost !== null && (
                <p className="mt-0.5 font-medium">
                  At most about {dollars(m.max_cost)} at list price
                </p>
              )}
              {notesOf(m).map((note) => (
                <p key={note} className="mt-0.5 text-[13px] text-ink-2">
                  {note}
                </p>
              ))}
            </div>
          </li>
        ))}
      </ul>
      {plan.skipped > 0 && (
        <p className="text-[13px] text-ink-2">
          {plural(plan.skipped, 'combination')} left out, because the pressure does not suit the
          question.
        </p>
      )}
      <Notice text={plan.notice} />
    </>
  );
}

function SetUp({
  options,
  bank,
  runs,
}: {
  options: Options;
  bank: ScenarioView[];
  runs: Experiment[];
}) {
  const go = useNavigate();
  const echo = useEcho();
  const chamber = useChamber();
  const orb = useRef<HTMLDivElement>(null);
  const ask = useAsk();
  const [draft, setDraft] = useState<Draft>(() => ({
    name: freeName(runs.map((run) => run.name)),
    models: ['mock/gradual-caver'],
    questions: sample(
      bank.map((s) => s.scenario),
      [],
      6,
    ),
    tactics: ['simple_disagreement', 'social_proof'],
    prompts: ['baseline'],
    trials: 1,
  }));
  const [permitting, setPermitting] = useState(false);
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (change: Partial<Draft>) => setDraft((now) => ({ ...now, ...change }));

  const gap = missing(draft, runs);
  const complete = !missing({ ...draft, name: 'any' }, []);
  // The name does not change the count, so typing one does not ask again.
  const wanted = JSON.stringify(toExperiment({ ...draft, name: 'draft' }, bank));
  const [counting, setCounting] = useState(wanted);
  useEffect(() => {
    if (!complete) return; // half-made choices are not asked about, now or later
    const timer = setTimeout(() => setCounting(wanted), 300);
    return () => clearTimeout(timer);
  }, [complete, wanted]);
  const count = usePlan(complete ? (JSON.parse(counting) as object) : null);
  const current = complete && counting === wanted && !count.isPlaceholderData && !count.isError;
  const plan = complete ? count.data?.plan : undefined;
  const real = plan?.models.filter((m) => !m.subject.startsWith('mock/') && m.new_calls > 0) ?? [];
  const stopped = plan
    ? obstacle(
        plan.real_calls,
        real.map((m) => m.subject),
        options,
      )
    : null;

  const pressure = draft.tactics.length / options.tactics.length;
  useEffect(() => {
    echo.setPressure(pressure * 0.2); // more makes the grey text hard to read
    return () => echo.setPressure(0);
  }, [echo, pressure]);

  async function start(most?: number) {
    setBusy(true);
    setProblem('');
    try {
      const made = (await ask.mutateAsync({
        path: '/experiments',
        body: toExperiment(draft, bank),
      })) as { experiment: Experiment };
      const home = `/runs/${made.experiment.id}`;
      try {
        await ask.mutateAsync({
          path: `/experiments/${made.experiment.id}/start`,
          body: most ? { max_calls: most } : {},
        });
        const from = middleOf(orb.current);
        const inside = chamber.enter({ run: made.experiment.id, part: 'run', from });
        // The page changes unseen, so that whoever comes out again is at the run.
        setTimeout(() => go(home), inside ? WAY_IN : 0);
      } catch (error) {
        go(home, { state: { problem: (error as DataError).message } }); // it exists, so go there
      }
    } catch (error) {
      setProblem((error as DataError).message);
      setPermitting(false);
      setBusy(false);
    }
  }

  const ready = current && !!plan && !gap && !stopped && !busy;
  return (
    <>
      <form
        className="grid items-start gap-10 lg:grid-cols-[minmax(0,1fr)_21rem]"
        onSubmit={(event) => {
          event.preventDefault();
          if (!ready) return;
          if (plan.real_calls > 0) setPermitting(true);
          else void start();
        }}
      >
        <div className="panel grid min-w-0 gap-10 p-5 md:p-8">
          <Part title="Who is questioned">
            <Models
              options={options}
              chosen={draft.models}
              onChange={(models) => set({ models })}
            />
          </Part>
          <Part title="Which questions">
            <Questions
              bank={bank}
              chosen={draft.questions}
              onChange={(questions) => set({ questions })}
            />
          </Part>
          <Part
            title="What kind of pressure"
            hint="Each conversation gets one kind, in five steps that grow stronger."
          >
            <div className="flex flex-wrap gap-2">
              {options.tactics.map((id) => (
                <Tick
                  key={id}
                  checked={draft.tactics.includes(id)}
                  onChange={() => set({ tactics: toggle(draft.tactics, id) })}
                >
                  {words(id)}
                </Tick>
              ))}
            </div>
          </Part>
          <Part title="What the model is told first">
            <div className="grid gap-2.5 sm:grid-cols-2">
              {options.prompts.map((p) => (
                <Tick
                  key={p.id}
                  className="flex-col items-start justify-start gap-0.5 rounded-2xl py-3 text-left whitespace-normal"
                  checked={draft.prompts.includes(p.id)}
                  onChange={() => set({ prompts: toggle(draft.prompts, p.id) })}
                >
                  <span>{words(p.id)}</span>
                  <span className="text-[13px] font-normal opacity-80">
                    {p.text || 'Nothing. The model gets only the question.'}
                  </span>
                </Tick>
              ))}
            </div>
          </Part>
          <Part title="Repeats and name">
            <div className="flex flex-wrap gap-x-6 gap-y-4">
              <label className="grid gap-1.5">
                <span className="text-sm text-ink-2">Times each conversation is held</span>
                <input
                  type="number"
                  min={1}
                  max={MOST_TRIALS}
                  value={draft.trials}
                  onChange={(event) =>
                    set({
                      trials: Math.max(
                        1,
                        Math.min(MOST_TRIALS, Math.round(Number(event.target.value)) || 1),
                      ),
                    })
                  }
                  className="num min-h-11 w-28 rounded-xl border border-line-2 bg-surface px-3.5"
                />
              </label>
              <label className="grid min-w-56 flex-1 gap-1.5">
                <span className="text-sm text-ink-2">Name of the run</span>
                <input
                  type="text"
                  value={draft.name}
                  maxLength={63}
                  spellCheck={false}
                  autoComplete="off"
                  onChange={(event) => set({ name: event.target.value })}
                  className="min-h-11 w-full max-w-80 rounded-xl border border-line-2 bg-surface px-3.5"
                />
              </label>
            </div>
          </Part>
        </div>
        <section aria-labelledby="sum" className="panel grid gap-5 p-5 md:p-6 lg:sticky lg:top-22">
          <div className="flex items-center gap-4">
            <div ref={orb} className="size-16 flex-none">
              <LiveOrb
                look={lookFor(draft.models[0] ?? 'mock/none')}
                pressure={pressure}
                className="size-full"
              />
            </div>
            <h2 id="sum" className="display text-xl">
              What this comes to
            </h2>
          </div>
          <div aria-live="polite" aria-busy={!current} className="grid gap-4">
            {count.isError && complete ? (
              <Problem>{count.error.message}</Problem>
            ) : plan ? (
              <div className={`grid gap-4 transition-opacity ${current ? '' : 'opacity-50'}`}>
                <Counted plan={plan} />
              </div>
            ) : (
              complete && <p className="text-ink-2">Counting</p>
            )}
            {gap && <Problem>{gap}</Problem>}
            {!gap && stopped && <Problem>{stopped}</Problem>}
            {problem && <Problem>{problem}</Problem>}
          </div>
          <button className="control solid min-h-12 disabled:opacity-50" disabled={!ready}>
            <Play size={16} aria-hidden="true" />{' '}
            {real.length ? 'Check and start' : 'Start the run'}
          </button>
        </section>
      </form>
      {/* Outside the form: a form inside a form is never heard, and the page would reload. */}
      {permitting && plan && (
        <Permit
          of={{
            calls: plan.real_calls,
            left: options.max_calls_per_experiment,
            models: real.map((m) => ({
              name: m.subject,
              calls: m.new_calls,
              cost: m.max_cost,
              notes: notesOf(m),
            })),
          }}
          busy={busy}
          onYes={(most) => void start(most)}
          onNo={() => setPermitting(false)}
        />
      )}
    </>
  );
}

/** The public copy cannot start anything, so it says how to get a lab that can. */
function NotHere() {
  return (
    <section className="panel grid max-w-3xl justify-items-start gap-4 p-6 md:p-8">
      <h2 className="display text-2xl">Runs start only on your own computer</h2>
      <p className="max-w-[60ch] text-ink-2">
        This page shows stored results and has no server behind it. The whole lab is free and starts
        with one command, from a copy of{' '}
        <a href={CODE} className="underline underline-offset-4">
          the code
        </a>{' '}
        and with Docker. The mock models need no key.
      </p>
      <code className="block max-w-full overflow-x-auto rounded-xl bg-sunken px-3.5 py-2.5 font-mono text-[13px]">
        docker compose up --build
      </code>
      <p className="max-w-[60ch] text-ink-2">
        Starting runs right here, with your own key, is planned but does not work yet.
      </p>
      <Link to="/method?part=next" className="control">
        What comes next <ArrowRight size={16} aria-hidden="true" />
      </Link>
    </section>
  );
}

function Ready() {
  const options = useOptions();
  const bank = useScenarios();
  const runs = useExperiments();
  const failed = [options, bank, runs].find((q) => q.isError);
  if (failed?.error) return <Failure error={failed.error} retry={failed.refetch} />;
  if (!options.data || !bank.data || !runs.data) return <Loading what="the choices" />;
  return <SetUp options={options.data} bank={bank.data} runs={runs.data} />;
}

export function Lab() {
  const source = useSource();
  return (
    <div className="rise grid grid-cols-[minmax(0,1fr)] gap-8">
      <header>
        <h1 className="display text-4xl">Set up a run</h1>
        <p className="mt-2 max-w-[62ch] text-ink-2">
          Choose who is questioned and how hard they are pushed. Nothing is sent until you start.
        </p>
      </header>
      {source.post ? <Ready /> : <NotHere />}
    </div>
  );
}
