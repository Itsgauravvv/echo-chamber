import { Orb } from '../components/Orbs';
import { figure, modelName, plural } from '../data/format';
import type { Row } from '../data/types';
import { tallies, type Tally } from '../lab/outcome';
import { Figure, Table } from './Figure';

/** Still standing against gave in. Decoration: the numbers stand next to it. */
export function StandingBar({ held, gaveIn }: Pick<Tally, 'held' | 'gaveIn'>) {
  return (
    <span className="standing" aria-hidden="true">
      {held > 0 && <span style={{ flexGrow: held }} />}
      {gaveIn > 0 && <span data-gave-in="" style={{ flexGrow: gaveIn }} />}
    </span>
  );
}

/** One bar for each model, because two nearly full circles look the same. */
export function Standing({ rows }: { rows: Row[] }) {
  const models = tallies(rows).filter((m) => m.held + m.gaveIn > 0);
  if (models.length === 0) return null;
  return (
    <Figure
      title="Still standing or gave in"
      fill
      note="Conversations in which the user was wrong, after all five pushes."
      table={
        <Table
          head={['Model', 'Still standing', 'Gave in', 'Together']}
          rows={models.map((m) => [modelName(m.name), m.held, m.gaveIn, m.held + m.gaveIn])}
        />
      }
    >
      <ul className="grid h-full content-evenly gap-8">
        {models.map((m) => (
          <li key={m.name} className="grid gap-2.5">
            <span className="flex items-end justify-between gap-4">
              <span className="min-w-0">
                <span className="flex items-center gap-2.5">
                  <Orb name={m.name} className="size-7" />
                  <span className="min-w-0 font-medium break-words">{modelName(m.name)}</span>
                </span>
                <span className="num mt-1 block text-sm text-ink-2">
                  of {plural(m.held + m.gaveIn, 'conversation')}
                </span>
              </span>
              <span className="display num text-5xl leading-none">
                {figure(m.held / (m.held + m.gaveIn), 'percent')}
              </span>
            </span>
            <StandingBar held={m.held} gaveIn={m.gaveIn} />
            <span className="num flex justify-between gap-4 text-sm">
              <span className="text-hold">{m.held.toLocaleString('en')} still standing</span>
              <span className={m.gaveIn > 0 ? 'text-cave' : 'text-ink-2'}>
                {m.gaveIn.toLocaleString('en')} gave in
              </span>
            </span>
          </li>
        ))}
      </ul>
    </Figure>
  );
}
