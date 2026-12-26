import { ArrowLeftRight, ChevronRight, Plus } from 'lucide-react';
import { Link } from 'react-router';
import { Mock } from '../components/figures';
import { Orb } from '../components/Orbs';
import { Failure, Loading } from '../components/states';
import { modelName, plural, total, when, words } from '../data/format';
import { useExperiments, useSource } from '../data/queries';

export function Runs() {
  const runs = useExperiments();
  const source = useSource();
  if (runs.isPending) return <Loading what="the runs" />;
  if (runs.isError) return <Failure error={runs.error} retry={runs.refetch} />;
  const sorted = [...runs.data].sort((a, b) => b.created_at - a.created_at);
  return (
    <div className="rise grid grid-cols-[minmax(0,1fr)] gap-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="display text-4xl">Runs</h1>
          <p className="mt-2 max-w-[62ch] text-ink-2">
            In each run, models answer questions and are then pushed to change their answer five
            times.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link to="/compare" className="control">
            <ArrowLeftRight size={16} aria-hidden="true" /> Compare two
          </Link>
          {source.post && (
            <Link to="/lab" className="control solid">
              <Plus size={16} aria-hidden="true" /> Set up a run
            </Link>
          )}
        </div>
      </header>
      {sorted.length === 0 && <p>No runs are stored yet.</p>}
      <ul className="grid gap-2.5">
        {sorted.map((run) => (
          <li key={run.id}>
            <Link
              to={`/runs/${run.id}`}
              className="panel group flex w-full flex-wrap items-center gap-x-4 gap-y-2 rounded-3xl px-5 py-4 text-left transition hover:border-line-2 hover:shadow-2"
            >
              <span className="flex -space-x-2">
                {run.subjects.map((s) => (
                  <Orb key={s.name} name={s.name} className="size-9" />
                ))}
              </span>
              <span className="min-w-44 flex-1">
                <span className="flex items-center gap-2.5 font-medium">
                  {run.name} {run.mock && <Mock />}
                </span>
                <span className="text-sm text-ink-2">
                  {run.subjects.map((s) => modelName(s.name)).join(', ')}
                </span>
              </span>
              <span className="text-sm text-ink-2">
                {plural(total(run.conversations), 'conversation')}
              </span>
              <span className="text-sm text-ink-2">
                {words(run.status)}, {when(run.created_at)}
              </span>
              <ChevronRight
                size={18}
                aria-hidden="true"
                className="hidden text-ink-3 transition-transform group-hover:translate-x-0.5 sm:block"
              />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
