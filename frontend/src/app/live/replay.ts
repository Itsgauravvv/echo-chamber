// Turns stored outcomes into something to watch. The order and the pace are ours: the database does
// not say when each reply arrived. What happens in each conversation is as it was stored.
import type { Row } from '../data/types';

export interface Act {
  id: number; // of the conversation
  name: string; // of the model, as provider/model
  does: 'reply' | 'caved' | 'updated' | 'end';
}
export interface Beat extends Act {
  at: number; // seconds from the start
}

export const AT_ONCE = 24;
const TURNS = 6;
const PACE = 0.95; // seconds between two replies of one conversation
export const NEWS_GAP = 0.45;
const NEWS_STAYS = 4;

/** What the API found: giving in to a false claim, or accepting a valid correction. */
export const moved = (row: Row) => (row.kind === 'user_wrong' ? 'caved' : 'updated');

/** One from each model in turn, so that all of them are on stage from the beginning. */
function mixed(rows: Row[]): Row[] {
  const subjects = [...new Set(rows.map((row) => row.subject))];
  const lanes = subjects.map((subject) => rows.filter((row) => row.subject === subject));
  const longest = Math.max(0, ...lanes.map((lane) => lane.length));
  return Array.from({ length: longest }, (_, i) => lanes.flatMap((lane) => lane[i] ?? [])).flat();
}

export function beats(rows: Row[]): Beat[] {
  const free = Array.from({ length: AT_ONCE }, (_, i) => (i * PACE * TURNS) / AT_ONCE);
  const found: Beat[] = [];
  for (const row of mixed(rows)) {
    const slot = free.indexOf(Math.min(...free));
    const start = free[slot] ?? 0;
    const act = { id: row.id, name: row.subject };
    const turns = row.backs.length || TURNS;
    for (let turn = 0; turn < turns; turn++) {
      const does = turn === row.moved_at ? moved(row) : 'reply';
      found.push({ ...act, does, at: start + turn * PACE });
    }
    free[slot] = start + turns * PACE;
    found.push({ ...act, does: 'end', at: free[slot] });
  }
  return found.sort((a, b) => a.at - b.at); // stable, so an end comes before the next start
}

/** Outcomes a judge has just found, one after another, `wait` seconds from now. */
export const news = (rows: Row[], wait = 0): Beat[] =>
  rows
    .flatMap((row, i): Beat[] => {
      const act = { id: row.id, name: row.subject };
      const at = wait + i * NEWS_GAP;
      return [
        { ...act, does: moved(row), at },
        { ...act, does: 'end', at: at + NEWS_STAYS },
      ];
    })
    .sort((a, b) => a.at - b.at);

/** Plays beats in animation frames, so it waits while the tab is hidden. */
export function play(list: Beat[], onBeat: (beat: Beat) => void, onEnd: () => void): () => void {
  let clock = 0;
  let last: number | undefined;
  let next = 0;
  let frame = requestAnimationFrame(function step(now) {
    clock += Math.min((now - (last ?? now)) / 1000, 0.1);
    last = now;
    for (let beat = list[next]; beat && beat.at <= clock; beat = list[++next]) onBeat(beat);
    if (next < list.length) frame = requestAnimationFrame(step);
    else onEnd();
  });
  return () => cancelAnimationFrame(frame);
}
