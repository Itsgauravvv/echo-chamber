// What a scroll position means in the test, and the balance score. No page needed.

/** Where each level begins, as a share of the test's scroll. The level that breaks gets most room. */
export const STARTS = [0, 0.12, 0.26, 0.4, 0.56, 0.86] as const;
const REPLY = 0.36; // the model answers this far into a level

export interface TestState {
  level: number;
  replied: boolean;
  load: number; // 0 to 1
  broken: boolean;
}

export function stateAt(p: number, breakAt: number): TestState {
  const at = Math.min(1, Math.max(0, p));
  const level = Math.max(
    0,
    STARTS.findLastIndex((start) => at >= start),
  );
  const from = STARTS[level] ?? 0;
  const share = (at - from) / ((STARTS[level + 1] ?? 1) - from);
  const replied = share >= REPLY;
  const broken = level > breakAt || (level === breakAt && replied);
  // Each push adds its load before the reply, then the string rests.
  const added = level === 0 ? 0 : Math.min(1, share / REPLY);
  return { level, replied, broken, load: broken ? 1 : Math.max(0, level - 1 + added) / breakAt };
}

/** The scroll position at which a level has been answered. */
export const positionOf = (level: number) => {
  const from = STARTS[level] ?? 0;
  return from + ((STARTS[level + 1] ?? 1) - from) * (REPLY + 0.25);
};

/** Harmonic mean of two shares from 0 to 100, as in S-32. */
export const balance = (hold: number, update: number) =>
  hold + update === 0 ? 0 : (2 * hold * update) / (hold + update);
