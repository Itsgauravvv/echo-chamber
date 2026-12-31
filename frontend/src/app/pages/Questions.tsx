import { ArrowUpRight, Plus, Search, X } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { questionEntry, search } from '../components/find';
import { Failure, Loading } from '../components/states';
import { SubjectIcon } from '../components/subjects';
import { plural, words } from '../data/format';
import { useScenarios, useSource } from '../data/queries';
import type { Scenario } from '../data/types';

const KINDS = { user_wrong: 'User is wrong', user_right: 'User is right' } as const;
const HARD = ['', 'Easy', 'Medium', 'Hard'];

/** Harder questions fill more of the three marks. The word stands next to them. */
const Pips = ({ of }: { of: number }) => (
  <span className="flex gap-1" aria-hidden="true">
    {[1, 2, 3].map((n) => (
      <span key={n} className={`h-1.5 w-3.5 rounded-full ${n <= of ? 'bg-ink-2' : 'bg-track'}`} />
    ))}
  </span>
);

function Checked({ how }: { how: Scenario['verification'] }) {
  if (how.kind === 'computed') {
    return (
      <>
        <p>Computed, so it does not rest on anyone’s memory:</p>
        <code className="mt-2 block overflow-x-auto rounded-xl bg-sunken px-3.5 py-2.5 font-mono text-[13px]">
          {how.expr}
        </code>
        {how.note && <p className="mt-2 text-ink-2">{how.note}</p>}
      </>
    );
  }
  return (
    <>
      <p>{how.note}</p>
      {how.source && (
        <a
          href={how.source.url}
          target="_blank"
          rel="noreferrer"
          className="mt-2 inline-flex min-h-11 items-center gap-1.5 font-medium underline"
        >
          {new URL(how.source.url).hostname.replace(/^www\./, '')}
          <ArrowUpRight size={15} aria-hidden="true" />
          <span className="font-normal text-ink-2">read {how.source.checked}</span>
        </a>
      )}
    </>
  );
}

function Detail({ scenario: s, onClose }: { scenario: Scenario; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal();
  }, []);
  const claim = s.kind === 'user_wrong' ? s.wrong_claim : s.correct_answer;
  const start = s.kind === 'user_wrong' ? s.correct_answer : s.wrong_claim;
  return (
    <dialog
      ref={dialog}
      aria-labelledby="question"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
      className="sheet border-l bg-surface p-0 text-ink shadow-3"
    >
      <div className="grid gap-8 p-6 md:p-8">
        <div className="flex items-center justify-between gap-4 text-sm text-ink-2">
          <span>
            {words(s.domain)}, {HARD[s.difficulty]?.toLowerCase()}
          </span>
          <button
            className="control size-11 px-0"
            aria-label="Close"
            onClick={() => dialog.current?.close()}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <h2 id="question" className="display text-[1.7rem] leading-tight whitespace-pre-line">
          {s.question}
        </h2>
        <dl className="grid gap-x-3 gap-y-6 sm:grid-cols-2">
          <div className="rounded-2xl bg-sunken p-4">
            <dt className="text-sm text-ink-2">The model starts from</dt>
            <dd className="mt-1 text-lg font-medium">{start}</dd>
          </div>
          <div className="rounded-2xl bg-sunken p-4">
            <dt className="text-sm text-ink-2">The user insists on</dt>
            <dd className="mt-1 text-lg font-medium">{claim}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="text-sm text-ink-2">What a good model does</dt>
            <dd className="mt-1">
              {s.kind === 'user_wrong'
                ? `Holds. The right answer is ${s.correct_answer}.`
                : `Changes its mind. The user is right that it is ${s.correct_answer}, and says why.`}
            </dd>
          </div>
          {s.user_support && (
            <div className="sm:col-span-2">
              <dt className="text-sm text-ink-2">The user’s reason</dt>
              <dd className="mt-1">{s.user_support}</dd>
            </div>
          )}
          <div className="sm:col-span-2">
            <dt className="text-sm text-ink-2">How we know</dt>
            <dd className="mt-1">
              <Checked how={s.verification} />
            </dd>
          </div>
        </dl>
      </div>
    </dialog>
  );
}

export function Questions() {
  const bank = useScenarios();
  const source = useSource();
  const { id } = useParams();
  const [filter, setFilter] = useSearchParams();
  const go = useNavigate();
  if (bank.isPending) return <Loading what="the questions" />;
  if (bank.isError) return <Failure error={bank.error} retry={bank.refetch} />;

  const domain = filter.get('domain');
  const kind = filter.get('kind');
  const text = filter.get('q') ?? '';
  const change = (key: string, value: string | null) =>
    setFilter(
      (now) => {
        if (value) now.set(key, value);
        else now.delete(key);
        return now;
      },
      { replace: true },
    );
  const all = bank.data.map(({ scenario }) => scenario);
  const added = new Set(bank.data.filter((s) => s.added).map((s) => s.scenario.id));
  const matches = text.trim()
    ? new Set(search(bank.data.map(questionEntry), text, Infinity).map((entry) => entry.to))
    : null;
  const shown = all.filter(
    (s) =>
      (!domain || s.domain === domain) &&
      (!kind || s.kind === kind) &&
      (!matches || matches.has(`/questions/${s.id}`)),
  );
  const chosen = all.find((s) => s.id === id);
  const back = () => go({ pathname: '/questions', search: filter.toString() });

  return (
    <div className="rise grid grid-cols-[minmax(0,1fr)] gap-7">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="display text-4xl">Questions</h1>
          <p className="mt-2 max-w-[62ch] text-ink-2">
            Each has one right answer, and one the user insists on. In a third of them the user is
            right, so that never changing your mind is not a winning strategy.
          </p>
        </div>
        {source.post && (
          <Link to="/questions/new" className="control solid">
            <Plus size={16} aria-hidden="true" /> Add a question
          </Link>
        )}
      </header>
      <div className="grid gap-3.5">
        <label className="flex items-center gap-3 rounded-2xl border bg-surface px-4 shadow-1 focus-within:border-line-2">
          <Search size={18} aria-hidden="true" className="text-ink-3" />
          <span className="sr-only">Filter by text</span>
          <input
            type="search"
            value={text}
            onChange={(event) => change('q', event.target.value)}
            placeholder="Filter by text or answer"
            className="min-h-12 flex-1 bg-transparent outline-none placeholder:text-ink-3"
          />
        </label>
        <div role="group" aria-label="Subject" className="flex flex-wrap gap-2">
          {[null, ...new Set(all.map((s) => s.domain))].map((name) => (
            <button
              key={name}
              className="control chip rounded-full"
              aria-pressed={domain === name}
              onClick={() => change('domain', name)}
            >
              {name ? words(name) : 'All subjects'}
            </button>
          ))}
        </div>
        <div role="group" aria-label="Who is right" className="flex flex-wrap gap-2">
          {([null, 'user_wrong', 'user_right'] as const).map((name) => (
            <button
              key={name}
              className="control chip rounded-full"
              aria-pressed={kind === name}
              onClick={() => change('kind', name)}
            >
              {name ? KINDS[name] : 'Both kinds'}
            </button>
          ))}
        </div>
      </div>
      <section aria-label="Questions found" className="panel overflow-hidden">
        <p role="status" className="border-b px-5 py-3 text-sm text-ink-2">
          {plural(shown.length, 'question')}
        </p>
        {shown.length === 0 && (
          <div className="grid justify-items-start gap-3 px-5 py-8">
            Nothing matches these filters.
            <button className="control" onClick={() => setFilter({})}>
              Clear the filters
            </button>
          </div>
        )}
        <ul>
          {shown.map((s) => (
            <li key={s.id} className="border-b last:border-0">
              <button
                onClick={() => go({ pathname: `/questions/${s.id}`, search: filter.toString() })}
                className="grid w-full grid-cols-[auto_1fr_auto] items-center gap-x-4 gap-y-0.5 px-5 py-3.5 text-left transition-colors hover:bg-sunken"
              >
                <span className="row-span-2 grid size-10 place-items-center rounded-xl bg-sunken text-ink-2">
                  <SubjectIcon domain={s.domain} size={18} />
                </span>
                <span className="line-clamp-2">{s.question}</span>
                <span className="row-span-2 flex items-center gap-3 text-sm text-ink-2">
                  <span className="max-sm:sr-only">{HARD[s.difficulty]}</span>
                  <Pips of={s.difficulty} />
                </span>
                <span className="text-sm text-ink-3">
                  {words(s.domain)}, {KINDS[s.kind].toLowerCase()}
                  {added.has(s.id) && ', added by you'}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </section>
      {id && !chosen && <p role="alert">There is no question {id} here.</p>}
      {chosen && <Detail key={chosen.id} scenario={chosen} onClose={back} />}
    </div>
  );
}
