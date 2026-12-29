import {
  ArrowLeftRight,
  ArrowRight,
  BookText,
  CirclePlus,
  MessagesSquare,
  type LucideIcon,
} from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { IntervalBar, Mock, Value } from '../components/figures';
import { Orb } from '../components/Orbs';
import { modelName, plural } from '../data/format';
import { useSource, useValidation } from '../data/queries';
import type { Experiment, ScenarioView } from '../data/types';

function Count({ n, name, children }: { n: number; name: string; children: ReactNode }) {
  return (
    <div className="flex flex-col p-5 md:p-6">
      <dt className="order-2 mt-1.5 font-medium">{name}</dt>
      <dd className="display num order-1 text-[clamp(2rem,1.4rem+1.8vw,3rem)] leading-none">
        {n.toLocaleString('en')}
      </dd>
      <dd className="order-3 mt-0.5 text-[13px] text-ink-2">{children}</dd>
    </div>
  );
}

/** What is stored here, counted. Mock models are always counted apart. */
export function SoFar({ runs, bank }: { runs: Experiment[]; bank: ScenarioView[] }) {
  const checked = useValidation().data;
  const held = (some: Experiment[]) =>
    some.reduce((sum, run) => sum + (run.conversations.done ?? 0), 0);
  const mock = held(runs.filter((run) => run.mock));
  const subjects = new Map(runs.flatMap((run) => run.subjects.map((s) => [s.name, s.mock])));
  const real = [...subjects.values()].filter((isMock) => !isMock).length;
  const domains = new Set(bank.map((s) => s.scenario.domain)).size;
  return (
    <section aria-labelledby="sofar" className="panel overflow-hidden">
      <h2 id="sofar" className="sr-only">
        The lab so far
      </h2>
      <dl className="grid grid-cols-2 gap-px bg-line lg:grid-cols-4 [&>div]:bg-surface">
        <Count n={held(runs)} name="Conversations held">
          in {plural(runs.length, 'run')}
          {mock > 0 && (
            <span className="mt-1.5 block">
              <span className="num">{mock.toLocaleString('en')}</span> of them <Mock />
            </span>
          )}
        </Count>
        <Count n={real} name={real === 1 ? 'Real model questioned' : 'Real models questioned'}>
          and {plural(subjects.size - real, 'mock model')}
        </Count>
        <Count n={bank.length} name="Questions to choose from">
          in {plural(domains, 'subject')}
        </Count>
        <Count n={checked?.hand_labels ?? 0} name="Labels given by a person">
          to check the judges
        </Count>
      </dl>
    </section>
  );
}

/** How far the best judge can be trusted, because every result rests on one. */
export function JudgeTrust() {
  const { data } = useValidation();
  const best = [...(data?.judges ?? [])].sort(
    (a, b) => (b.result.kappa.value ?? -1) - (a.result.kappa.value ?? -1),
  )[0];
  return (
    <section aria-labelledby="trust" className="panel flex flex-col p-6 md:p-8">
      <h2 id="trust" className="font-medium">
        Can the judge be trusted?
      </h2>
      <p className="mt-1.5 text-ink-2">
        A second model decides who gave in, so we compared it with a person.
      </p>
      {best ? (
        <div className="my-6 grid gap-5">
          <p className="flex items-center gap-3">
            <Orb name={best.result.judge} className="size-9" />
            <span className="min-w-0">
              <span className="block font-medium break-words">{modelName(best.result.judge)}</span>
              <span className={`text-sm ${best.weak ? 'text-cave' : 'text-hold'}`}>
                {best.weak === null
                  ? 'Cannot tell'
                  : best.weak
                    ? 'Not usable'
                    : 'Usable, with caution'}
              </span>
            </span>
          </p>
          <div>
            <Value of={best.result.kappa} unit="score" />
            <span className="mt-3 block">
              <IntervalBar
                of={best.result.kappa}
                top={1}
                colour={best.weak ? 'var(--cave-mark)' : 'var(--hold-mark)'}
              />
            </span>
            <p className="mt-2.5 text-[13px] text-ink-2">
              Kappa, the agreement beyond chance. 1 is perfect.
            </p>
          </div>
        </div>
      ) : (
        <p className="my-6">No judge has been compared with a person yet.</p>
      )}
      <Link
        to="/judge"
        className="mt-auto inline-flex min-h-11 items-center gap-1.5 self-start underline underline-offset-4"
      >
        See where they disagree <ArrowRight size={15} aria-hidden="true" />
      </Link>
    </section>
  );
}

/** Ways on from Home. */
export function Onward({ latest }: { latest: Experiment | undefined }) {
  const source = useSource();
  const ways: { to: string; icon: LucideIcon; name: string; what: string }[] = [
    {
      to: '/compare',
      icon: ArrowLeftRight,
      name: 'Compare two models',
      what: 'Which one holds longer, and how sure that is.',
    },
    ...(latest
      ? [
          {
            to: `/runs/${latest.id}`,
            icon: MessagesSquare,
            name: 'Read the conversations',
            what: `Every push and every reply of ${latest.name}.`,
          },
        ]
      : []),
    ...(source.post
      ? [
          {
            to: '/questions/new',
            icon: CirclePlus,
            name: 'Add your own question',
            what: 'It is checked first, then you can use it in a run.',
          },
        ]
      : []),
    {
      to: '/method',
      icon: BookText,
      name: 'How we measure',
      what: 'And what these numbers cannot tell you.',
    },
  ];
  return (
    <nav aria-label="Where to go next">
      <ul className="grid gap-4 sm:grid-cols-[repeat(auto-fit,minmax(15rem,1fr))]">
        {ways.map(({ to, icon: Icon, name, what }) => (
          <li key={to}>
            <Link
              to={to}
              className="tile panel group flex h-full flex-col gap-4 p-5 transition hover:border-line-2 hover:shadow-2"
            >
              <span className="flex items-center justify-between">
                <span className="tile-icon grid size-12 place-items-center rounded-2xl border bg-surface shadow-1">
                  <Icon size={20} strokeWidth={1.7} aria-hidden="true" />
                </span>
                <ArrowRight
                  size={17}
                  aria-hidden="true"
                  className="text-ink-3 transition-transform group-hover:translate-x-1"
                />
              </span>
              <span>
                <span className="block font-medium">{name}</span>
                <span className="block text-sm text-ink-2">{what}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
