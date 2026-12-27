// Where the chamber's replies and labels come from: the lab while it works, or a stored run.
import type { Source } from '../data/client';
import type { Row } from '../data/types';
import { CELLS, type Score } from './score';

export interface FeedEvents {
  onLost(lost: boolean): void;
  onEnd(): void; // nothing more will come
}

/** `judge`: only labels by this one. Another may have read the same replies before. */
export function feed(
  source: Source,
  run: number,
  rows: Row[],
  score: Score,
  judge: string | null,
  on: FeedEvents,
): () => void {
  if (!source.follow) {
    for (const row of rows) {
      // Labels say how many replies there were. Without them only a finished conversation is known.
      const turns = row.backs.length || (row.status === 'done' ? CELLS : 0);
      for (let n = 0; n < turns; n++) score.say(row.id, n);
      row.backs.forEach((backs, n) => {
        if (n > 0 || row.opening !== 'scripted') score.label(row.id, n, backs);
      });
    }
    on.onEnd();
    return () => {};
  }
  // From the beginning, because a quick run can be over before this page is listening.
  return source.follow(`/experiments/${run}/events?after=0-0`, {
    onProgress({ new_turns, new_labels }) {
      on.onLost(false);
      for (const { conversation_id, number } of new_turns) score.say(conversation_id, number);
      for (const { conversation_id, number, judge: by, backs } of new_labels) {
        if (by === judge) score.label(conversation_id, number, backs);
      }
    },
    onLost: () => on.onLost(true),
    onEnd: on.onEnd,
  });
}
