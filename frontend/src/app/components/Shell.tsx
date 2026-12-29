import {
  ArrowLeftRight,
  BookOpen,
  BookText,
  CircleHelp,
  Ellipsis,
  FlaskConical,
  House,
  MessagesSquare,
  PanelLeft,
  Scale,
  Search,
  SlidersHorizontal,
} from 'lucide-react';
import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { NavLink, useLocation, useNavigationType } from 'react-router';
import { APP_NAME } from '../../shared/branding';
import { LOGO } from '../../shared/logo';
import { onPrefs, prefs, setCalm, setTheme, type Theme } from '../../shared/prefs';
import { LOCAL_API } from '../data/client';
import { useExperiments, useSource } from '../data/queries';
import { ChamberGate } from '../chamber/Gate';
import { LiveLab } from '../live/Live';
import { NowPlaying } from '../live/NowPlaying';
import { EchoField } from './Field';
import { Finder } from './Finder';
import { Orb } from './Orbs';

export const PAGES = [
  { to: '/', name: 'Home', icon: House },
  { to: '/lab', name: 'Lab', icon: FlaskConical },
  { to: '/runs', name: 'Runs', icon: MessagesSquare },
  { to: '/compare', name: 'Compare', icon: ArrowLeftRight, wide: true },
  { to: '/questions', name: 'Questions', icon: CircleHelp },
  { to: '/judge', name: 'Judge check', icon: Scale, wide: true },
  { to: '/method', name: 'Method', icon: BookText, wide: true },
] as const;

const usePrefs = () => useSyncExternalStore(onPrefs, prefs);

function Wordmark({ small = false }: { small?: boolean }) {
  return (
    <a
      href="../"
      className="flex min-h-11 items-center gap-2.5 rounded-xl px-2"
      aria-label={`${APP_NAME}, front page`}
    >
      <span className="size-8 flex-none" dangerouslySetInnerHTML={{ __html: LOGO }} />
      {!small && <span className="display text-[19px] whitespace-nowrap">{APP_NAME}</span>}
    </a>
  );
}

function Sidebar({ narrow }: { narrow: boolean }) {
  const source = useSource();
  const runs = useExperiments().data ?? [];
  const live = source.kind === 'live';
  const item =
    'flex min-h-11 items-center gap-3 rounded-xl px-3 text-ink-2 transition-colors hover:bg-sunken hover:text-ink aria-[current=page]:bg-sunken aria-[current=page]:text-ink aria-[current=page]:font-medium';
  return (
    <aside
      className={`glass sticky top-0 z-20 hidden h-dvh flex-none flex-col border-r px-3 py-4 transition-[width] duration-300 md:flex ${narrow ? 'w-[70px]' : 'w-[268px]'}`}
    >
      <Wordmark small={narrow} />
      <nav aria-label="Lab" className="mt-5 grid gap-1">
        {PAGES.map(({ to, name, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={item}
            title={narrow ? name : undefined}
          >
            <Icon size={19} strokeWidth={1.8} aria-hidden="true" className="flex-none" />
            <span className={narrow ? 'sr-only' : ''}>{name}</span>
          </NavLink>
        ))}
      </nav>
      {runs.length > 0 && !narrow && (
        <nav aria-label="Recent runs" className="mt-7 grid gap-1">
          <h2 className="px-3 pb-1 text-[13px] text-ink-3">Recent runs</h2>
          {[...runs]
            .sort((a, b) => b.created_at - a.created_at)
            .slice(0, 5)
            .map((run) => (
              <NavLink key={run.id} to={`/runs/${run.id}`} className={item}>
                <Orb name={run.subjects[0]?.name ?? run.name} className="size-[19px]" />
                <span className="truncate">{run.name}</span>
              </NavLink>
            ))}
        </nav>
      )}
      <div
        className="mt-auto flex items-center gap-3 rounded-2xl border bg-surface px-3 py-2.5"
        title={
          live ? 'Read from the API on this computer' : 'Read from the files stored with this site'
        }
      >
        <span
          aria-hidden="true"
          className="size-2.5 flex-none rounded-full"
          style={{ background: live ? 'var(--hold-mark)' : 'var(--ink-3)' }}
        />
        <p className={narrow ? 'sr-only' : 'leading-tight'}>
          <span className="block text-sm font-medium">
            {live ? 'This computer' : 'Stored demo'}
          </span>
          <span className="text-[13px] text-ink-3">
            {live ? 'Live from the lab’s API' : 'No server needed'}
          </span>
        </p>
      </div>
    </aside>
  );
}

function Display() {
  const { theme, calm, calmBySystem } = usePrefs();
  const themes: Theme[] = ['system', 'light', 'dark'];
  return (
    <>
      <button className="control w-10 px-0" popoverTarget="display" aria-label="Theme and motion">
        <SlidersHorizontal size={17} aria-hidden="true" />
      </button>
      <div
        id="display"
        popover="auto"
        className="fixed inset-auto top-16 right-4 m-0 w-72 rounded-3xl border bg-surface p-4 text-ink shadow-3"
      >
        <div
          role="radiogroup"
          aria-label="Theme"
          className="grid grid-cols-3 gap-1 rounded-2xl bg-sunken p-1"
        >
          {themes.map((name) => (
            <label
              key={name}
              className="grid min-h-10 cursor-pointer place-items-center rounded-xl text-sm text-ink-2 capitalize has-checked:bg-surface has-checked:font-medium has-checked:text-ink has-checked:shadow-1 has-focus-visible:outline-2"
            >
              <input
                type="radio"
                name="theme"
                className="sr-only"
                checked={theme === name}
                onChange={() => setTheme(name)}
              />
              {name}
            </label>
          ))}
        </div>
        <label className="mt-3 flex min-h-11 cursor-pointer items-center justify-between gap-3 px-1">
          <span>
            Less motion
            {calmBySystem && (
              <span className="block text-[13px] text-ink-3">Set by your system</span>
            )}
          </span>
          <input
            type="checkbox"
            role="switch"
            checked={calm}
            disabled={calmBySystem}
            onChange={(event) => setCalm(event.target.checked)}
            className="size-5 accent-(--ink)"
          />
        </label>
      </div>
    </>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const source = useSource();
  const [narrow, setNarrow] = useState(false);
  const [finding, setFinding] = useState(false);
  const { pathname, state } = useLocation();
  const moved = useNavigationType();
  const inRuns = /^\/(runs|conversations)\b/.test(pathname);
  const here = PAGES.findLast(({ to }) =>
    to === '/' ? pathname === '/' : to === '/runs' ? inRuns : pathname.startsWith(to),
  );
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);
  const section = inRuns ? pathname : (here?.to ?? pathname); // a question opens over its list
  const back = moved === 'POP' || !!(state as { back?: boolean } | null)?.back;
  const heights = useRef(new Map<string, number>()); // how far down each page was left

  useEffect(() => {
    document.title = `${here?.name ?? 'Not found'} | ${APP_NAME} lab`;
    if (first.current) first.current = false;
    else {
      scrollTo({ top: (back && heights.current.get(section)) || 0 });
      main.current?.focus({ preventScroll: true }); // so that a screen reader hears the new page
    }
    const keep = () => heights.current.set(section, scrollY);
    addEventListener('scroll', keep, { passive: true });
    return () => removeEventListener('scroll', keep);
    // `back` belongs to the move that changed the section.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [section, here?.name]);

  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setFinding(true);
      }
    };
    addEventListener('keydown', shortcut);
    return () => removeEventListener('keydown', shortcut);
  }, []);

  return (
    <EchoField>
      <LiveLab>
        <ChamberGate>
          <a
            href="#main"
            onClick={(e) => {
              e.preventDefault();
              main.current?.focus();
            }}
            className="control sr-only z-50 focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
          >
            Skip to content
          </a>
          <div className="relative z-10 flex min-h-dvh">
            <Sidebar narrow={narrow} />
            <div className="flex min-w-0 flex-1 flex-col">
              <header className="glass sticky top-0 z-30 flex h-16 items-center gap-2 border-b px-3 md:px-5">
                <button
                  className="control hidden w-10 border-transparent bg-transparent px-0 md:inline-flex"
                  aria-label={narrow ? 'Widen the sidebar' : 'Narrow the sidebar'}
                  onClick={() => setNarrow(!narrow)}
                >
                  <PanelLeft size={18} aria-hidden="true" />
                </button>
                <div className="md:hidden">
                  <Wordmark small />
                </div>
                <span className="font-medium">{here?.name ?? 'Not found'}</span>
                <button
                  className="control ml-auto justify-start text-ink-3 lg:mx-auto lg:w-80"
                  onClick={() => setFinding(true)}
                  aria-keyshortcuts="Control+K"
                >
                  <Search size={17} aria-hidden="true" />
                  <span className="sr-only font-normal lg:not-sr-only">Search everything</span>
                  <kbd
                    aria-hidden="true"
                    className="ml-auto hidden rounded-md border px-1.5 font-mono text-xs text-ink-2 lg:inline"
                  >
                    Ctrl K
                  </kbd>
                </button>
                {source.kind === 'live' && (
                  <a className="control hidden sm:inline-flex" href={`${LOCAL_API}/docs`}>
                    <BookOpen size={16} aria-hidden="true" /> API docs
                  </a>
                )}
                <Display />
              </header>
              <main
                ref={main}
                id="main"
                tabIndex={-1}
                className="mx-auto w-full max-w-[1240px] flex-1 px-4 pt-8 pb-32 outline-none md:px-8 md:pb-20"
              >
                {children}
              </main>
            </div>
          </div>
          <nav
            aria-label="Lab, bottom"
            className="glass fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t pb-[env(safe-area-inset-bottom)] md:hidden"
          >
            {/* Five fit on a phone. The rest is under More. */}
            {PAGES.filter((page) => !('wide' in page)).map(({ to, name, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className="grid min-h-15 place-items-center content-center gap-0.5 text-xs text-ink-2 aria-[current=page]:font-medium aria-[current=page]:text-ink"
              >
                <Icon size={20} strokeWidth={1.8} aria-hidden="true" />
                {name}
              </NavLink>
            ))}
            <button
              type="button"
              popoverTarget="more"
              data-here={!!here && 'wide' in here}
              className="grid min-h-15 place-items-center content-center gap-0.5 text-xs text-ink-2 data-[here=true]:font-medium data-[here=true]:text-ink"
            >
              <Ellipsis size={20} strokeWidth={1.8} aria-hidden="true" />
              More
            </button>
          </nav>
          <nav
            id="more"
            popover="auto"
            aria-label="More pages"
            className="fixed inset-auto right-3 bottom-20 m-0 w-60 rounded-3xl border bg-surface p-2 text-ink shadow-3"
          >
            {PAGES.filter((page) => 'wide' in page).map(({ to, name, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                onClick={(event) =>
                  event.currentTarget.closest<HTMLElement>('nav')?.hidePopover?.()
                }
                className="flex min-h-12 items-center gap-3 rounded-2xl px-3.5 hover:bg-sunken aria-[current=page]:bg-sunken aria-[current=page]:font-medium"
              >
                <Icon size={19} strokeWidth={1.8} aria-hidden="true" />
                {name}
              </NavLink>
            ))}
          </nav>
          <NowPlaying />
          {finding && <Finder onClose={() => setFinding(false)} />}
        </ChamberGate>
      </LiveLab>
    </EchoField>
  );
}
