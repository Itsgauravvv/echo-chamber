// Counts visits and loading times on the public website, with Vercel's own scripts. They exist only
// there, so a copy that anybody else builds, the containers included, has none of this in it.
import { inject, pageview } from '@vercel/analytics';
import { injectSpeedInsights } from '@vercel/speed-insights';

let setKind: ((kind: string) => void) | undefined;

/** What somebody searched for stays with them, and what follows "#" is told by `visited`. */
const bare = <E extends { url: string }>(event: E): E => ({
  ...event,
  url: event.url.replace(/[?#].*$/, ''),
});

/** `/runs/6` is a page of the kind `/app/runs/[id]`. */
export const kindOf = (path: string) =>
  `/app${path.replace(/^\/(runs|conversations|questions)\/(?!new$)[^/]+$/, '/$1/[id]')}`;

/** Vercel does not see the dashboard change pages, because its addresses follow a "#". */
export function countVisits(pages: 'by itself' | 'by hand' = 'by itself') {
  if (!import.meta.env.ON_VERCEL) return;
  const byHand = pages === 'by hand';
  inject({ mode: 'production', beforeSend: bare, disableAutoTrack: byHand });
  const speed = injectSpeedInsights({ beforeSend: bare, ...(byHand && { route: kindOf('/') }) });
  setKind = speed?.setRoute;
}

/** A page of the dashboard was opened. */
export function visited(path: string) {
  if (!import.meta.env.ON_VERCEL) return;
  const kind = kindOf(path);
  setKind?.(kind);
  pageview({ path: `/app${path}`, route: kind });
}
