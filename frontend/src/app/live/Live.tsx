import { useQueryClient } from '@tanstack/react-query';
import {
  createContext,
  use,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { onPrefs } from '../../shared/prefs';
import { useEcho } from '../components/Field';
import { ofRuns, useSource } from '../data/queries';
import type { Experiment, Rows } from '../data/types';
import { judgeToAsk } from '../lab/judges';
import { beats, play } from './replay';
import { watchLab, type Watched } from './watch';

export interface Replay {
  run: Experiment;
  done: number;
  of: number;
  failed: boolean; // it could not be loaded
}

interface Live {
  watched: Watched | null; // what the lab is doing now
  replay: Replay | null;
  start(run: Experiment): void;
  stop(): void;
}

const LiveContext = createContext<Live>({
  watched: null,
  replay: null,
  start: () => {},
  stop: () => {},
});
export const useLive = () => use(LiveContext);

/** Follows the lab and plays stored runs, in the background and as numbers for `NowPlaying`. */
export function LiveLab({ children }: { children: ReactNode }) {
  const source = useSource();
  const queries = useQueryClient();
  const echo = useEcho();
  const [watched, setWatched] = useState<Watched | null>(null);
  const [replay, setReplay] = useState<Replay | null>(null);
  const halt = useRef(() => {});

  const stop = useCallback(() => {
    halt.current();
    halt.current = () => {};
    echo.clear();
    setReplay(null);
  }, [echo]);

  const start = useCallback(
    (run: Experiment) => {
      stop();
      let off = false;
      let end = () => {};
      halt.current = () => {
        off = true;
        end();
      };
      const judge = judgeToAsk(run);
      const by = judge ? `?judge=${encodeURIComponent(judge)}` : '';
      const path = `/experiments/${run.id}/conversations${by}`;
      setReplay({ run, done: 0, of: 0, failed: false });
      queries
        .fetchQuery({ queryKey: [source.kind, path], queryFn: () => source.get<Rows>(path) })
        .then(({ conversations }) => {
          if (off) return;
          const rows = conversations.filter((row) => row.status !== 'pending');
          setReplay({ run, done: 0, of: rows.length, failed: false });
          end = play(
            beats(rows),
            (beat) => {
              echo.act(beat);
              if (beat.does === 'end') setReplay((now) => now && { ...now, done: now.done + 1 });
            },
            () => {
              const closing = setTimeout(stop, 6000);
              end = () => clearTimeout(closing);
            },
          );
        })
        .catch(() => {
          if (!off) setReplay({ run, done: 0, of: 0, failed: true });
        });
    },
    [echo, queries, source, stop],
  );

  useEffect(() => {
    const unwatch = watchLab(source, {
      onRuns: (runs) => queries.setQueryData([source.kind, '/experiments'], runs),
      onAct: echo.act,
      onState(state) {
        if (state) {
          halt.current(); // what happens now comes before a replay
          halt.current = () => {};
          setReplay(null);
        } else echo.clear();
        setWatched(state);
      },
      onResults: () => void queries.invalidateQueries(ofRuns),
    });
    const calm = onPrefs((prefs) => {
      if (prefs.calm) stop();
    });
    return () => {
      unwatch();
      calm();
      halt.current();
    };
  }, [echo, queries, source, stop]);

  const live = useMemo(() => ({ watched, replay, start, stop }), [watched, replay, start, stop]);
  return <LiveContext value={live}>{children}</LiveContext>;
}
