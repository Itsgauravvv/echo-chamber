import { ArrowRight, Play, Square } from 'lucide-react';
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { Link } from 'react-router';
import { onPrefs, prefs } from '../../shared/prefs';
import { Mock } from '../components/figures';
import { Orb } from '../components/Orbs';
import { plural } from '../data/format';
import type { Experiment } from '../data/types';
import { useLive } from './Live';
import { canDraw } from './stage';

const SPEAK = 15_000; // a screen reader hears how far it is at most this often

/** Plays a stored run in the background. Not offered where nothing could be seen. */
export function ReplayButton({ run }: { run: Experiment }) {
  const { watched, replay, start, stop } = useLive();
  const { calm } = useSyncExternalStore(onPrefs, prefs);
  if (calm || watched || run.status === 'running' || run.turns === 0 || !canDraw()) return null;
  const on = replay?.run.id === run.id;
  return (
    <button className="control" onClick={() => (on ? stop() : start(run))}>
      {on ? <Square size={14} aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}
      {on ? 'Stop the replay' : 'Replay in the background'}
    </button>
  );
}

function Key({ colour, broken = false, text }: { colour: string; broken?: boolean; text: string }) {
  return (
    <span className="flex items-center gap-1.5 whitespace-nowrap">
      <span
        aria-hidden="true"
        className={`size-3 rounded-full border-2 ${broken ? 'border-dashed' : ''}`}
        style={{ borderColor: colour }}
      />
      {text}
    </span>
  );
}

/** Says in words what the background shows, like a player at the bottom of the page. */
export function NowPlaying() {
  const { watched, replay, stop } = useLive();
  const now = watched ?? replay;
  const run = now?.run;
  const doing = watched?.doing ?? 'replay';
  const title = run && { holding: 'Running', judging: 'Judging', replay: 'Replay of' }[doing];
  let state = '';
  if (watched?.lost) state = 'Connection lost, trying again';
  else if (replay && !watched && replay.failed) state = 'The replay could not be loaded';
  else if (replay && !watched && !replay.of) state = 'Loading';
  else if (watched?.of === null) state = `${plural(watched.done, 'reply', 'replies')} labelled`;
  else if (now?.of) {
    state = `${now.done.toLocaleString('en')} of ${plural(now.of, 'conversation')}`;
  }
  const words = run ? `${title} ${run.name}${run.mock ? ', mock data' : ''}: ${state}` : '';

  const latest = useRef('');
  const [said, setSaid] = useState('');
  useEffect(() => {
    latest.current = words;
  }, [words]);
  const topic = run && `${doing} ${run.id}`;
  useEffect(() => {
    const say = () => setSaid(latest.current);
    const first = setTimeout(say, 300);
    const later = topic ? setInterval(say, SPEAK) : undefined;
    return () => {
      clearTimeout(first);
      clearInterval(later);
    };
  }, [topic]);

  return (
    <>
      <p role="status" className="sr-only">
        {said}
      </p>
      {run && (
        <section
          aria-label="Now in the background"
          className="playing glass fixed inset-x-3 z-30 mx-auto flex w-fit max-w-[calc(100vw-1.5rem)] items-center gap-3 overflow-hidden rounded-3xl border py-2.5 pr-2.5 pl-3.5 shadow-3 md:gap-4"
        >
          <span className="hidden -space-x-2 sm:flex">
            {run.subjects.slice(0, 3).map((s) => (
              <Orb key={s.name} name={s.name} className="size-8" />
            ))}
          </span>
          <div className="min-w-0 leading-snug">
            <p className="flex items-center gap-2 text-sm font-medium">
              <span className="truncate">
                {title} {run.name}
              </span>
              {run.mock && (
                <span className="flex-none">
                  <Mock />
                </span>
              )}
            </p>
            <p className="num text-[13px] text-ink-2">{state}</p>
            <p className="mt-0.5 flex flex-wrap gap-x-3 text-[13px] text-ink-2">
              {doing === 'holding' ? (
                'Who gave in shows once it is judged'
              ) : (
                <>
                  <Key colour="var(--cave-mark)" broken text="Gave in" />
                  <Key colour="var(--hold-mark)" text="Accepted a correction" />
                </>
              )}
            </p>
          </div>
          <Link
            to={`/runs/${run.id}`}
            className="control w-11 flex-none px-0"
            aria-label={`Open ${run.name}`}
          >
            <ArrowRight size={16} aria-hidden="true" />
          </Link>
          {!watched && (
            <button
              className="control solid w-11 flex-none px-0"
              onClick={stop}
              aria-label="Stop the replay"
            >
              <Square size={13} fill="currentColor" aria-hidden="true" />
            </button>
          )}
          {!!now?.of && (
            <span
              aria-hidden="true"
              className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-ink transition-transform duration-500"
              style={{ transform: `scaleX(${now.done / now.of})` }}
            />
          )}
        </section>
      )}
    </>
  );
}
