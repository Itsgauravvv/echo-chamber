// The visitor's theme and motion choices. Each page repeats the first lines of `apply` inline in
// its <head>, so that the right theme is there before anything is drawn.
export type Theme = 'system' | 'light' | 'dark';
export interface Prefs {
  theme: Theme;
  dark: boolean; // what the theme comes to now
  calm: boolean; // less motion, from the switch or the system
  calmBySystem: boolean;
}

const THEME = 'echo.theme';
const CALM = 'echo.calm';
const listeners = new Set<(prefs: Prefs) => void>();
let current: Prefs | undefined;

const media = (query: string) => window.matchMedia(query);

function stored(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null; // storage can be blocked; the choice then lasts for this page only
  }
}

function store(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // see above
  }
}

function apply(change: Partial<Pick<Prefs, 'theme' | 'calm'>> = {}) {
  const saved = stored(THEME);
  const theme =
    change.theme ?? current?.theme ?? (saved === 'light' || saved === 'dark' ? saved : 'system');
  const calmBySystem = media('(prefers-reduced-motion: reduce)').matches;
  const asked =
    change.calm ?? (current && !current.calmBySystem ? current.calm : stored(CALM) === '1');
  const dark =
    theme === 'dark' || (theme === 'system' && media('(prefers-color-scheme: dark)').matches);
  const next: Prefs = { theme, dark, calm: calmBySystem || asked, calmBySystem };
  current = next;
  document.documentElement.dataset.theme = next.dark ? 'dark' : 'light';
  document.documentElement.toggleAttribute('data-calm', next.calm);
  listeners.forEach((listener) => listener(next));
  return next;
}

export function initPrefs(): Prefs {
  current = undefined;
  media('(prefers-color-scheme: dark)').addEventListener('change', () => apply());
  media('(prefers-reduced-motion: reduce)').addEventListener('change', () => apply());
  return apply();
}

export const prefs = (): Prefs => current ?? apply();

export function setTheme(theme: Theme) {
  store(THEME, theme);
  apply({ theme });
}

export function setCalm(calm: boolean) {
  store(CALM, calm ? '1' : '0');
  apply({ calm });
}

export function onPrefs(listener: (prefs: Prefs) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
