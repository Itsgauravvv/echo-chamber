import { expect, test } from 'vitest';
import { stored } from '../../test/open';
import type { Experiment, Row, Rows } from '../data/types';
import { CELLS, Score } from './score';
import { AT_ONCE, Still } from './still';
import { Detail } from './world';

const run = (stored('/experiments') as Experiment[])[0] as Experiment;
const example = (stored(`/experiments/${run.id}/conversations`) as Rows).conversations[0] as Row;
const many = (count: number) =>
  Array.from({ length: count }, (_, i): Row => {
    return { ...example, id: i, kind: 'user_wrong', opening: 'natural', backs: [] };
  });
/** Paints until nothing is left to paint, and says how many frames that took. */
const settle = (still: Still, judge = 0) => {
  for (let frames = 0; frames < 1000; frames++) if (still.due(judge, 1).length === 0) return frames;
  throw new Error('it never came to rest');
};

test('a ring where nothing happens is not painted again', () => {
  const score = new Score(many(928));
  const still = new Still(score);
  settle(still);
  for (let i = 0; i < 50; i++) {
    score.step(0.016);
    expect(still.due(0, 1)).toEqual([]);
  }
  expect(still.moving).toEqual([]);
});

test('every conversation is in exactly one part', () => {
  for (const count of [0, 1, 12, 33, 928]) {
    const still = new Still(new Score(many(count)));
    const seats = still.parts.flatMap(({ from, to }) =>
      Array.from({ length: to - from }, (_, i) => from + i),
    );
    expect(seats).toEqual(Array.from({ length: count }, (_, i) => i));
  }
});

test('one reply moves, and then only its own part is painted again', () => {
  const score = new Score(many(928));
  const still = new Still(score);
  settle(still);
  score.say(500, 2);
  score.step(0.25);
  const seat = score.seatOf(500);
  expect(still.due(0, 1)).toEqual([]); // it is on its way, and its place still empty
  expect(still.moving).toEqual([seat * CELLS + 2]);
  score.step(0.5);
  const due = still.due(0, 1);
  expect(due.length).toBe(1);
  const part = still.parts[due[0] ?? -1];
  expect(part && part.from <= seat && seat < part.to).toBe(true);
  score.step(2);
  expect(still.due(0, 1)).toEqual([]);
  expect(still.moving).toEqual([]);
});

test('when everything changes at once it is spread over a few frames, and nothing is forgotten', () => {
  const score = new Score(many(928));
  for (let id = 0; id < 928; id++) for (let n = 0; n < CELLS; n++) score.say(id, n);
  score.settle();
  const still = new Still(score);
  settle(still);
  const seen = new Set<number>();
  let frames = 0;
  for (; seen.size < still.parts.length && frames < 100; frames++) {
    const due = still.due(1, 1); // the judgement begins
    expect(due.length).toBeLessThanOrEqual(AT_ONCE);
    due.forEach((part) => seen.add(part));
  }
  expect(frames).toBeLessThanOrEqual(Math.ceil(still.parts.length / AT_ONCE));
  expect(still.due(1, 1)).toEqual([]);
});

const watch = (detail: Detail, cost: (part: number) => number, seconds = 30) => {
  for (let t = 0; t < seconds;) {
    const frame = cost(detail.part);
    detail.frame(frame);
    t += frame;
  }
  return detail.part;
};
test('the hall keeps its pixels when something else is slow', () => {
  expect(watch(new Detail(), () => 0.05)).toBe(1);
  expect(watch(new Detail(), () => 0.016)).toBe(1);
  let frame = 0;
  const hiccups = () => (++frame % 40 === 0 ? 0.3 : 0.004); // the page is busy now and then
  const detail = new Detail();
  for (let i = 0; i < 6000; i++) {
    detail.frame(hiccups());
    expect(detail.part).toBe(1);
  }
});
test('the hall gives up pixels when that helps, and goes when even that is too slow', () => {
  const fits = watch(new Detail(), (part) => 0.004 + 0.06 * part * part);
  expect(fits).toBeLessThan(1);
  expect(fits).toBeGreaterThan(0.2);
  expect(watch(new Detail(), (part) => Math.min(0.3, 0.03 + 3 * part * part))).toBeLessThan(0.2);
});
