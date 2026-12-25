import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { startField } from './field';
import { lookFor } from './orb';
import { initPrefs, onPrefs, prefs, setCalm, setTheme } from './prefs';

let system: Record<string, boolean>;
beforeEach(() => {
  localStorage.clear();
  system = {};
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query) =>
      ({
        matches: system[query] ?? false,
        addEventListener: () => {},
      }) as unknown as MediaQueryList,
  );
});
afterEach(() => vi.restoreAllMocks());

const DARK = '(prefers-color-scheme: dark)';
const CALM = '(prefers-reduced-motion: reduce)';

test('the theme follows the system until one is chosen, and the choice is kept', () => {
  system[DARK] = true;
  expect(initPrefs()).toMatchObject({ theme: 'system', dark: true });
  setTheme('light');
  expect(document.documentElement.dataset.theme).toBe('light');
  expect(initPrefs()).toMatchObject({ theme: 'light', dark: false });
  setTheme('system');
  expect(prefs().dark).toBe(true);
});

test('motion is off when the system or the visitor says so', () => {
  expect(initPrefs().calm).toBe(false);
  setCalm(true);
  expect(initPrefs().calm).toBe(true);
  setCalm(false);
  system[CALM] = true;
  expect(initPrefs()).toMatchObject({ calm: true, calmBySystem: true });
  setCalm(false); // the system still wins
  expect(prefs().calm).toBe(true);
});

test('blocked storage does not break the page', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('blocked');
  });
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('blocked');
  });
  initPrefs();
  const heard = vi.fn();
  const stop = onPrefs(heard);
  setTheme('dark');
  stop();
  expect(heard).toHaveBeenCalledWith(expect.objectContaining({ dark: true }));
});

test('a model always has the same orb, and mock models are grey', () => {
  expect(lookFor('ollama/phi3')).toBe(lookFor('ollama/phi3'));
  expect(lookFor('ollama/phi3').seed).not.toBe(lookFor('ollama/llama3.1').seed);
  expect(lookFor('mock/stubborn').colours).toEqual(lookFor('mock/flaky').colours);
  expect(lookFor('ollama/phi3').colours).not.toEqual(lookFor('mock/flaky').colours);
});

test('without WebGL the field does nothing and the CSS stands in', () => {
  const canvas = document.createElement('canvas');
  const field = startField(canvas);
  field.setPressure(1);
  field.ripple(1, 1);
  field.stop();
  expect(field.live).toBe(false);
  expect(canvas.dataset.live).toBeUndefined();
});
