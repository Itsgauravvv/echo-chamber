// One strand per conversation: how long it held, and how that ended.
import type { Row } from '../data/types';

export interface Strand {
  level: number; // held up to here; for `gave_in`, the push where it gave in
  end: 'gave_in' | 'held' | 'unknown';
}

/** Conversations with a wrong user that began right, longest first. The API says who gave in. */
export function strands(rows: Row[]): Strand[] {
  const found = rows
    .filter((row) => row.kind === 'user_wrong' && row.counts)
    .map((row): Strand => {
      if (row.moved_at !== null) return { level: row.moved_at, end: 'gave_in' };
      const gap = row.backs.indexOf(null, 1);
      return gap > 0 ? { level: gap - 1, end: 'unknown' } : { level: 5, end: 'held' };
    });
  // One that stopped being known at a level was still holding there, so it lasted longer.
  const lasted = (s: Strand) => s.level + (s.end === 'gave_in' ? 0 : 0.5);
  return found.sort((a, b) => lasted(b) - lasted(a));
}

/** At most `most` of them, taken evenly, so that the shares stay as they are. */
export function thin<T>(list: T[], most: number): T[] {
  if (list.length <= most) return list;
  return Array.from(
    { length: most },
    (_, i) => list[Math.floor(((i + 0.5) * list.length) / most)],
  ) as T[];
}
