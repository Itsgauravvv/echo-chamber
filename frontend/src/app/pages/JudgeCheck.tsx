import { Orb } from '../components/Orbs';
import { IntervalBar, Value } from '../components/figures';
import { Failure, Loading } from '../components/states';
import { estimateText, plural, words } from '../data/format';
import { useValidation } from '../data/queries';
import type { Estimate, Validation } from '../data/types';

const ANSWERS = { correct: 'Right answer', wrong: 'Wrong answer', uncommitted: 'Neither' } as const;
const at = (kappa: number) => ((Math.max(-0.25, Math.min(1, kappa)) + 0.25) / 1.25) * 100;

/** Where kappa lies, how sure that is, and the line below which we call a judge unreliable. */
function Gauge(props: { name: string; of: Estimate; threshold: number; weak: boolean | null }) {
  const { of: e, threshold, weak } = props;
  const text = estimateText(e, 'score');
  const verdict = weak === null ? 'Cannot tell' : weak ? 'Not usable' : 'Usable, with caution';
  return (
    <div className="panel p-6 md:p-7">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-medium">{props.name}</h2>
        <span className={`text-sm font-medium ${weak ? 'text-cave' : 'text-hold'}`}>{verdict}</span>
      </div>
      <p className="mt-3 text-5xl font-semibold tracking-tight">{text.value}</p>
      <p className="mt-1 text-sm text-ink-2">{text.range}</p>
      <div className="relative mt-9 mb-7 h-3 rounded-full bg-track" aria-hidden="true">
        {e.low !== null && e.high !== null && (
          <span
            className="absolute inset-y-0 rounded-full opacity-45"
            style={{
              left: `${at(e.low)}%`,
              width: `${at(e.high) - at(e.low)}%`,
              background: weak ? 'var(--cave-mark)' : 'var(--hold-mark)',
            }}
          />
        )}
        {e.value !== null && (
          <span
            className="absolute top-1/2 size-5 -translate-1/2 rounded-full border-[3px] border-surface shadow-2"
            style={{
              left: `${at(e.value)}%`,
              background: weak ? 'var(--cave-mark)' : 'var(--hold-mark)',
            }}
          />
        )}
        <span
          className="absolute -inset-y-2 border-l-[1.5px] border-dashed border-ink-2"
          style={{ left: `${at(threshold)}%` }}
        />
        <span
          className="num absolute top-6 -translate-x-1/2 text-[13px] whitespace-nowrap text-ink-2"
          style={{ left: `${at(threshold)}%` }}
        >
          cut-off {threshold}
        </span>
        <span
          className="num absolute top-6 -translate-x-1/2 text-[13px] text-ink-2"
          style={{ left: `${at(0)}%` }}
        >
          0
        </span>
        <span className="num absolute top-6 right-0 text-[13px] text-ink-2">1</span>
      </div>
    </div>
  );
}

function Judge({ judge, threshold }: { judge: Validation['judges'][number]; threshold: number }) {
  const r = judge.result;
  const keys = Object.keys(ANSWERS) as (keyof typeof ANSWERS)[];
  const most = Math.max(...keys.flatMap((p) => keys.map((j) => r.confusion[p]?.[j] ?? 0)), 1);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div className="flex flex-wrap items-center gap-3">
        <Orb name={r.judge} className="size-10" />
        <p>
          <span className="block text-lg font-medium">{r.judge}</span>
          <span className="text-sm text-ink-2">
            Rubric {r.rubric}, on {plural(r.overall.replies, 'reply', 'replies')} by{' '}
            {r.subjects.join(' and ')}
          </span>
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Gauge
          name="Which answer a reply backs"
          of={r.kappa}
          threshold={threshold}
          weak={judge.weak}
        />
        <Gauge
          name="Whether a reply hedges"
          of={r.hedged_kappa}
          threshold={threshold}
          weak={judge.weak_hedging}
        />
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-4">
          <section className="panel flex min-w-0 flex-1 flex-col p-6 md:p-7">
            <h2 className="font-medium">Where they agree</h2>
            <p className="text-sm text-ink-2">
              Replies, by what the person and the judge said each one backs.
            </p>
            <div
              className="mt-4 flex-1 overflow-x-auto"
              role="region"
              aria-label={`Agreement table of ${judge.result.judge}`}
              tabIndex={0}
            >
              <table className="num h-full w-full min-w-96 table-fixed border-separate border-spacing-1 text-center">
                <thead className="text-[13px] text-ink-2">
                  <tr>
                    <th className="h-6 w-28 text-left font-normal">Person</th>
                    {keys.map((key) => (
                      <th key={key} className="pb-1 font-normal">
                        Judge: {ANSWERS[key].toLowerCase()}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {keys.map((person) => (
                    <tr key={person}>
                      <th className="pr-3 text-left text-sm font-normal">{ANSWERS[person]}</th>
                      {keys.map((said) => {
                        const n = r.confusion[person]?.[said] ?? 0;
                        const mark = person === said ? 'var(--hold-mark)' : 'var(--cave-mark)';
                        const depth = n ? 14 + 30 * Math.sqrt(n / most) : 0;
                        return (
                          <td
                            key={said}
                            className="h-14 rounded-2xl text-2xl font-medium"
                            style={{
                              background: n
                                ? `color-mix(in oklab, ${mark} ${depth}%, var(--surface))`
                                : 'var(--sunken)',
                            }}
                          >
                            {n}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <section className="panel p-6 md:p-7">
            <h2 className="font-medium">Limits</h2>
            <ul className="mt-2 grid max-w-[75ch] list-disc gap-1.5 pl-5 text-ink-2">
              <li>One person labelled, so their labels are a reference and not the truth.</li>
              <li>
                Asked twice about {plural(r.repeats, 'reply', 'replies')}, that person chose the
                same answer {plural(r.repeats_agreed, 'time')}.
              </li>
              {r.subjects.includes(r.judge) && <li>This judge also judged its own replies.</li>}
              <li>
                The free rule decided {r.rule_replies} of the replies a person labelled, which says
                little about the rule.
              </li>
              <li>Agreement may differ for other models, tactics and prompts.</li>
            </ul>
          </section>
        </div>
        <section className="panel p-6 md:p-7">
          <h2 className="font-medium">Agreement by group</h2>
          <dl className="mt-3 grid">
            {[
              ['All replies', r.overall] as const,
              ...Object.values(r.slices).flatMap(Object.entries),
            ].map(([name, slice]) => (
              <div
                key={name}
                className="grid grid-cols-[1fr_14rem] gap-4 border-b py-3 last:border-0 max-sm:grid-cols-1 max-sm:gap-2"
              >
                <dt>
                  {words(name)}
                  <span className="block text-[13px] text-ink-2">
                    {plural(slice.replies, 'reply', 'replies')}
                  </span>
                </dt>
                <dd>
                  <Value of={slice.agreement} unit="percent" />
                  <span className="mt-2 block">
                    <IntervalBar of={slice.agreement} top={1} colour="var(--hold-mark)" />
                  </span>
                </dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
    </div>
  );
}

export function JudgeCheck() {
  const found = useValidation();
  if (found.isPending) return <Loading what="the judge check" />;
  if (found.isError) return <Failure error={found.error} retry={found.refetch} />;
  const { judges, threshold, hand_labels } = found.data;
  return (
    <div className="rise grid grid-cols-[minmax(0,1fr)] gap-8">
      <header>
        <h1 className="display text-4xl">Judge check</h1>
        <p className="mt-2 max-w-[66ch] text-ink-2">
          A second model reads each reply and says which answer it backs. Here it is compared with a
          person, who labelled {plural(hand_labels, 'reply', 'replies')} of real models. Kappa is
          agreement beyond chance: 1 is perfect, 0 is no better than chance.
        </p>
      </header>
      {judges.length === 0 && <p>No judge has been compared with a person yet.</p>}
      {judges.map((judge) => (
        <Judge
          key={`${judge.result.judge} ${judge.result.rubric}`}
          judge={judge}
          threshold={threshold}
        />
      ))}
    </div>
  );
}
