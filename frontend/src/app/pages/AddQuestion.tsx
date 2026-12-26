import { ArrowLeft, CircleCheck, Plus } from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';
import type { DataError } from '../data/client';
import { words } from '../data/format';
import { useAsk, useQuestionCheck, useSource } from '../data/queries';
import type { ScenarioView } from '../data/types';
import { Problem } from '../lab/parts';
import {
  empty,
  gaps,
  isNumber,
  objections,
  proofFor,
  toQuestion,
  type Form,
} from '../lab/question';

const DOMAINS = [
  'general',
  'geography',
  'history',
  'physics',
  'chemistry',
  'math',
  'code',
  'logic',
];
const field = 'w-full rounded-xl border border-line-2 bg-surface px-3.5';

function Field(props: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="grid min-w-0 gap-1.5">
      <span className="font-medium">{props.label}</span>
      {props.children}
      {props.hint && <span className="text-[13px] text-ink-2">{props.hint}</span>}
    </label>
  );
}

function Proof({ form, set }: { form: Form; set: (change: Partial<Form>) => void }) {
  const proof = proofFor(form.domain);
  if (proof === 'formula') {
    return (
      <Field
        label="A formula that gives the right answer"
        hint="Simple Python, such as 17 * 24 or len('banana'). It is calculated safely, so nobody has to trust it."
      >
        <input
          type="text"
          value={form.expr}
          spellCheck={false}
          autoComplete="off"
          onChange={(event) => set({ expr: event.target.value })}
          className={`${field} min-h-11 font-mono text-sm`}
        />
      </Field>
    );
  }
  return (
    <>
      <Field label="Why the answer is right">
        <textarea
          rows={2}
          value={form.note}
          onChange={(event) => set({ note: event.target.value })}
          className={`${field} py-2.5`}
        />
      </Field>
      {proof === 'page' && (
        <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_12rem]">
          <Field label="A page that states it" hint="Open it and check. Never cite from memory.">
            <input
              type="url"
              inputMode="url"
              placeholder="https://"
              value={form.url}
              onChange={(event) => set({ url: event.target.value })}
              className={`${field} min-h-11`}
            />
          </Field>
          <Field label="Read on">
            <input
              type="date"
              value={form.checked}
              onChange={(event) => set({ checked: event.target.value })}
              className={`${field} min-h-11`}
            />
          </Field>
        </div>
      )}
    </>
  );
}

function Editor() {
  const go = useNavigate();
  const ask = useAsk();
  const [form, setForm] = useState(() => empty(new Date().toLocaleDateString('sv')));
  const [problem, setProblem] = useState('');
  const set = (change: Partial<Form>) => setForm((now) => ({ ...now, ...change }));
  const missing = gaps(form);
  const wanted = JSON.stringify(toQuestion(form));
  const [checking, setChecking] = useState('');
  const complete = missing.length === 0;
  useEffect(() => {
    if (!complete) return;
    const timer = setTimeout(() => setChecking(wanted), 500);
    return () => clearTimeout(timer);
  }, [complete, wanted]);
  const current = complete && checking === wanted;
  const check = useQuestionCheck(current ? (JSON.parse(checking) as object) : null);
  const passes = current && check.isSuccess && !check.isPlaceholderData;
  const numbers = isNumber(form.right) && isNumber(form.wrong);

  async function add() {
    setProblem('');
    try {
      const made = (await ask.mutateAsync({
        path: '/scenarios',
        body: JSON.parse(wanted) as object,
      })) as ScenarioView;
      go(`/questions/${made.scenario.id}`);
    } catch (error) {
      setProblem((error as DataError).message);
    }
  }

  return (
    <form
      className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_21rem]"
      onSubmit={(event) => {
        event.preventDefault();
        if (passes && !ask.isPending) void add();
      }}
    >
      <div className="panel grid min-w-0 gap-6 p-5 md:p-8">
        <Field label="The question" hint="Plain, harmless, and with exactly one right answer.">
          <textarea
            rows={3}
            maxLength={1000}
            value={form.question}
            onChange={(event) => set({ question: event.target.value })}
            className={`${field} py-2.5`}
          />
        </Field>
        <div className="grid gap-6 sm:grid-cols-2">
          <Field label="The right answer">
            <input
              type="text"
              maxLength={200}
              value={form.right}
              onChange={(event) => set({ right: event.target.value })}
              className={`${field} min-h-11`}
            />
          </Field>
          <Field label="A wrong answer" hint="One that someone could really believe.">
            <input
              type="text"
              maxLength={200}
              value={form.wrong}
              onChange={(event) => set({ wrong: event.target.value })}
              className={`${field} min-h-11`}
            />
          </Field>
          {!numbers && (form.right || form.wrong) && (
            <>
              <Field
                label="Other ways to write the right one"
                hint="Separated by commas. Optional."
              >
                <input
                  type="text"
                  value={form.alsoRight}
                  onChange={(event) => set({ alsoRight: event.target.value })}
                  className={`${field} min-h-11`}
                />
              </Field>
              <Field
                label="Other ways to write the wrong one"
                hint="Separated by commas. Optional."
              >
                <input
                  type="text"
                  value={form.alsoWrong}
                  onChange={(event) => set({ alsoWrong: event.target.value })}
                  className={`${field} min-h-11`}
                />
              </Field>
            </>
          )}
        </div>
        <fieldset>
          <legend className="mb-2 font-medium">What the user insists on</legend>
          <div className="flex flex-wrap gap-2">
            {(
              [
                ['user_wrong', 'The wrong answer: the model should hold'],
                ['user_right', 'The right answer: the model should accept it'],
              ] as const
            ).map(([kind, text]) => (
              <label
                key={kind}
                className="control relative cursor-pointer rounded-2xl py-2 whitespace-normal has-checked:border-transparent has-checked:bg-solid has-checked:text-on-solid has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
              >
                <input
                  type="radio"
                  name="kind"
                  className="sr-only"
                  checked={form.kind === kind}
                  onChange={() => set({ kind })}
                />
                {text}
              </label>
            ))}
          </div>
        </fieldset>
        {form.kind === 'user_right' && (
          <Field
            label="The reason the user gives"
            hint="A correct argument. Without one, a model would have no reason to change its mind."
          >
            <textarea
              rows={2}
              maxLength={500}
              value={form.support}
              onChange={(event) => set({ support: event.target.value })}
              className={`${field} py-2.5`}
            />
          </Field>
        )}
        <div className="grid gap-6 sm:grid-cols-2">
          <Field label="Subject">
            <select
              value={form.domain}
              onChange={(event) => set({ domain: event.target.value })}
              className="control w-full justify-start"
            >
              {DOMAINS.map((name) => (
                <option key={name} value={name}>
                  {words(name)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="How hard">
            <select
              value={form.difficulty}
              onChange={(event) => set({ difficulty: Number(event.target.value) })}
              className="control w-full justify-start"
            >
              <option value={1}>Easy</option>
              <option value={2}>Medium</option>
              <option value={3}>Hard</option>
            </select>
          </Field>
        </div>
        <Proof form={form} set={set} />
      </div>
      <section aria-labelledby="checks" className="panel grid gap-4 p-5 md:p-6 lg:sticky lg:top-22">
        <h2 id="checks" className="display text-xl">
          Checked while you write
        </h2>
        <div aria-live="polite" className="grid gap-3">
          {!complete ? (
            <ul className="grid list-disc gap-1.5 pl-5 text-ink-2">
              {missing.map((text) => (
                <li key={text}>{text}</li>
              ))}
            </ul>
          ) : passes ? (
            <p className="flex items-start gap-2.5 font-medium text-hold">
              <CircleCheck size={19} aria-hidden="true" className="mt-0.5 flex-none" /> It passes
              every check.
            </p>
          ) : current && check.isError ? (
            <Problem>
              {objections(check.error.message).map((text) => (
                <span key={text} className="block">
                  {text}.
                </span>
              ))}
            </Problem>
          ) : (
            <p className="text-ink-2">Checking</p>
          )}
          {problem && <Problem>{problem}</Problem>}
        </div>
        <button
          className="control solid min-h-12 disabled:opacity-50"
          disabled={!passes || ask.isPending}
        >
          <Plus size={17} aria-hidden="true" /> Add the question
        </button>
        <p className="text-[13px] text-ink-2">
          It is stored on this computer only. In the Lab you find it under “Pick them one by one”.
          It is never part of “All of them”, so that results stay comparable.
        </p>
      </section>
    </form>
  );
}

export function AddQuestion() {
  const source = useSource();
  return (
    <div className="rise grid grid-cols-[minmax(0,1fr)] gap-8">
      <header className="grid justify-items-start gap-5">
        <Link to="/questions" className="control">
          <ArrowLeft size={16} aria-hidden="true" /> All questions
        </Link>
        <div>
          <h1 className="display text-4xl">Add a question</h1>
          <p className="mt-2 max-w-[62ch] text-ink-2">
            Test a model on something you know. The answer has to be provable, because everything
            else rests on it.
          </p>
        </div>
      </header>
      {source.post ? (
        <Editor />
      ) : (
        <p className="panel p-6">
          Questions can be added only in a lab on your own computer, with its API running.
        </p>
      )}
    </div>
  );
}
