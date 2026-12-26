// Where the data comes from: the API on this computer, or the files written by
// `python -m sylab.api.snapshot`. Both answer under the same paths.
import { APP_NAME } from '../../shared/branding';
import type { Health, Progress } from './types';

// The browser test sets another address, so that it never meets a lab that is in use.
export const LOCAL_API: string = import.meta.env.VITE_API ?? 'http://127.0.0.1:8000';
// An API that has just started can take seconds to answer. Giving up early would show the stored demo
// instead of the visitor's own lab. Without an API the connection is refused, which takes no patience.
const PATIENCE = 8000;

export class DataError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export interface Follower {
  onProgress(progress: Progress): void;
  onLost(): void; // it goes on trying
  onEnd(): void;
}

export interface Source {
  kind: 'live' | 'snapshot';
  get<T>(path: string): Promise<T>;
  follow?(path: string, on: Follower): () => void; // only where something can change
  post?<T>(path: string, body?: object): Promise<T>; // only where the visitor may start things
}

const isLocal = (hostname: string) => ['localhost', '127.0.0.1', '[::1]'].includes(hostname);

async function read<T>(url: string, how?: RequestInit): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(url, how);
  } catch {
    throw new DataError('The data could not be reached.', 0);
  }
  const text = await reply.text();
  let body: unknown;
  try {
    body = JSON.parse(text);
  } catch {
    // A static host may answer an unknown path with a page.
    throw new DataError(reply.ok ? 'This is not part of the stored data.' : reply.statusText, 404);
  }
  if (!reply.ok) {
    const said = (body as { error?: unknown } | null)?.error;
    throw new DataError(typeof said === 'string' ? said : reply.statusText, reply.status);
  }
  return body as T;
}

/** The browser reconnects by itself and says what it saw last, so nothing is missed. */
function follow(path: string, on: Follower): () => void {
  const stream = new EventSource(LOCAL_API + path);
  const end = () => {
    stream.close();
    on.onEnd();
  };
  stream.addEventListener('progress', (event) => on.onProgress(JSON.parse(event.data) as Progress));
  stream.addEventListener('end', end);
  stream.addEventListener('error', () => {
    if (stream.readyState === EventSource.CLOSED)
      end(); // refused, so trying again is no use
    else on.onLost();
  });
  return () => stream.close();
}

const post = <T>(path: string, body: object = {}) =>
  read<T>(LOCAL_API + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

async function live(): Promise<Source | null> {
  try {
    const reply = await fetch(`${LOCAL_API}/health`, { signal: AbortSignal.timeout(PATIENCE) });
    const health = (await reply.json()) as Health;
    if (!reply.ok || health.name !== APP_NAME) return null; // something else uses the port
    const source: Source = { kind: 'live', get: (path) => read(LOCAL_API + path), follow };
    return health.read_only ? source : { ...source, post };
  } catch {
    return null;
  }
}

/** A public copy never asks for `localhost`: that would be the visitor's own computer. */
export async function connect(page: { hostname: string; href: string }): Promise<Source> {
  const found = isLocal(page.hostname) ? await live() : null;
  if (found) return found;
  const files = new URL('../snapshot', page.href.split('#')[0]).href; // the app lives in /app/
  const get = <T>(path: string) => read<T>(`${files}${path}.json`);
  return { kind: 'snapshot', get }; // nothing to ask first, so a slow connection saves a round trip
}
