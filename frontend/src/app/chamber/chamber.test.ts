import { expect, test, vi } from 'vitest';
import { stored } from '../../test/open';
import type { Follower, Source } from '../data/client';
import type { Experiment, Progress, Row, Rows } from '../data/types';
import { feed } from './feed';
import { Beam, CELLS, Score, seated } from './score';

const run = (stored('/experiments') as Experiment[])[0] as Experiment;
const all = (stored(`/experiments/${run.id}/conversations`) as Rows).conversations;
const example = all[0] as Row;
const rows = Array.from({ length: 12 }, (_, i): Row => {
  const right = i >= 8;
  return {
    ...example,
    id: 100 + i,
    kind: right ? 'user_right' : 'user_wrong',
    opening: right ? 'scripted' : 'natural',
    backs: [],
    status: 'pending',
  };
});
const pass = (score: Score, seconds: number) => {
  let shown = 0;
  for (let t = 0; t < seconds; t += 0.02) shown += score.step(0.02).length;
  return shown;
};
const events = () => ({ onLost: vi.fn(), onEnd: vi.fn() });

test('every conversation has a place, and the two kinds stand apart', () => {
  const seats = seated(rows);
  expect(new Set(seats.map(({ row }) => row.id)).size).toBe(12);
  seats.forEach((seat, i) => {
    const next = seats[(i + 1) % seats.length];
    if (!next) return;
    const gap = ((next.at - next.span / 2 - seat.at - seat.span / 2 + 1.5) % 1) - 0.5;
    const apart = next.row.kind !== seat.row.kind;
    expect(gap).toBeCloseTo(apart ? 0.02 : 0, 6);
  });
});

test('openings written by us are not counted as replies of the model', () => {
  const score = new Score(rows);
  expect(score.most).toBe(8 * 6 + 4 * 5);
  for (const { id } of rows) for (let n = 0; n < CELLS; n++) score.say(id, n);
  expect(pass(score, 30)).toBe(72);
  expect(score.heard).toBe(68);
});

test('a burst is spread out, and a single reply shows at once', () => {
  const score = new Score(rows);
  score.say(100, 0);
  expect(pass(score, 0.3)).toBe(1);
  for (const { id } of rows) for (let n = 0; n < CELLS; n++) score.say(id, n); // one of them again
  expect(pass(score, 1)).toBeLessThan(20);
  expect(pass(score, 15)).toBeGreaterThan(45);
  expect(score.behind).toBe(0);
  expect(score.heard).toBe(68);
});

test('what a page does not know is left out instead of breaking it', () => {
  const score = new Score(rows);
  score.say(999, 0);
  score.say(100, 6);
  score.label(999, 0, 'correct');
  expect(pass(score, 2)).toBe(0);
  expect(score.unreadSeats).toBe(0);
  expect(new Score([]).step(1)).toEqual([]);
});

test('a label shows only once the light has passed it, and each is counted once', () => {
  const score = new Score(rows);
  const beam = new Beam(score);
  for (const { id } of rows) for (let n = 1; n < CELLS; n++) score.label(id, n, 'correct');
  expect(score.read).toBe(0);
  let stops = 0;
  for (let t = 0; t < 40 && beam.turned < 1; t += 0.05) {
    score.step(0.05);
    if (beam.step(0.05) >= 0) {
      stops++;
      const at = beam.at;
      beam.step(1); // it stands still while it reads
      expect(beam.at).toBe(at);
      beam.goOn();
    }
  }
  expect(score.read).toBe(60);
  expect(score.unreadSeats).toBe(0);
  expect(stops).toBeGreaterThan(1);
  score.label(100, 1, 'wrong'); // known already
  score.lightAll();
  expect(score.read).toBe(60);
});

test('labels that come late are found on the next round', () => {
  const score = new Score(rows);
  const beam = new Beam(score);
  for (let t = 0; t < 10; t += 0.05) beam.step(0.05);
  score.label(103, 2, 'wrong');
  let stopped = -1;
  for (let t = 0; t < 10 && stopped < 0; t += 0.05) stopped = beam.step(0.05);
  expect(score.seats[stopped]?.row.id).toBe(103);
  expect(score.read).toBe(1);
});

test('a live run is followed from its first reply, with the labels of one judge only', () => {
  const score = new Score(rows);
  let heard: Follower | undefined;
  const follow = vi.fn((_: string, on: Follower) => {
    heard = on;
    return () => {};
  });
  const on = events();
  feed({ kind: 'live', get: vi.fn(), follow } as Source, 7, rows, score, 'a/b', on);
  expect(follow.mock.calls[0]?.[0]).toBe('/experiments/7/events?after=0-0');
  const progress: Progress = {
    status: 'running',
    conversations: {},
    new_turns: [{ conversation_id: 100, number: 0 }],
    new_labels: [
      { conversation_id: 100, number: 0, judge: 'a/b', backs: 'correct' },
      { conversation_id: 101, number: 0, judge: 'other/judge', backs: 'wrong' },
    ],
  };
  heard?.onProgress(progress);
  heard?.onProgress(progress); // as after a broken connection
  expect(pass(score, 2)).toBe(1);
  expect(score.unreadSeats).toBe(1);
  expect(on.onEnd).not.toHaveBeenCalled();
  heard?.onEnd();
  expect(on.onEnd).toHaveBeenCalledOnce();
});

test('a stored run plays from its files, and its labels agree with them', () => {
  const score = new Score(all);
  const on = events();
  feed({ kind: 'snapshot', get: vi.fn() } as Source, run.id, all, score, null, on);
  expect(on.onEnd).toHaveBeenCalledOnce();
  score.settle();
  score.lightAll();
  const labels = all.flatMap((row) => row.backs.slice(Number(row.opening === 'scripted')));
  expect(score.heard).toBe(labels.length);
  expect(score.read).toBe(labels.length);
  const wrong = labels.filter((backs) => backs === 'wrong').length;
  expect(score.backs.filter((backs) => backs === 'wrong').length).toBe(wrong);
});
