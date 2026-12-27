// What the chamber knows, kept apart from the drawing so that it can be tested. Every conversation has
// a seat on the crown around the model, with a cell for each of its six replies. Replies and labels
// often arrive in bursts, so they wait here and are shown at a pace that can be followed.
import type { Row } from '../data/types';

export const CELLS = 6;
const LIGHT_GAP = 0.07; // seconds between two cells of one seat lighting up
const SLOWEST = 5; // replies shown per second at least, while any are waiting
const CATCH_UP = 5; // seconds in which most of a burst is shown

export interface Seat {
  row: Row;
  at: number; // middle of its place on the crown: 0 to 1, clockwise from the top
  span: number; // its share of the crown
}
export type Backs = string | null;

const KIND_GAP = 0.02; // of the crown, between the two kinds of question

/** The two kinds of question stand apart, and within them the same model and pressure together. */
export function seated(rows: Row[]): Seat[] {
  const order = [...rows].sort(
    (a, b) =>
      b.kind.localeCompare(a.kind) ||
      a.subject.localeCompare(b.subject) ||
      a.prompt_id.localeCompare(b.prompt_id) ||
      a.tactic.localeCompare(b.tactic) ||
      a.id - b.id,
  );
  const kinds = new Set(order.map((row) => row.kind)).size;
  const gaps = kinds > 1 ? kinds * KIND_GAP : 0;
  const span = (1 - gaps) / Math.max(1, order.length);
  let from = gaps ? KIND_GAP / 2 : 0;
  return order.map((row, i) => {
    if (i > 0 && row.kind !== order[i - 1]?.kind) from += KIND_GAP;
    const seat = { row, at: from + span / 2, span };
    from += span;
    return seat;
  });
}

export class Score {
  readonly seats: Seat[];
  readonly said: Float64Array; // when each cell's reply was shown, or -1
  readonly told: Float64Array; // when each cell's label was shown, or -1
  readonly backs: (Backs | undefined)[];
  clock = 0;
  heard = 0; // replies shown, without the openings written by us
  read = 0; // labels shown
  newest = -1; // seat of the last reply shown
  private readonly index: Map<number, number>;
  private readonly arrived = new Set<number>();
  private readonly waiting: number[] = [];
  private readonly unread = new Map<number, Set<number>>(); // seat -> cells with a label to show
  private owed = 0;

  constructor(rows: Row[]) {
    this.seats = seated(rows);
    this.index = new Map(this.seats.map(({ row }, i) => [row.id, i]));
    this.said = new Float64Array(this.seats.length * CELLS).fill(-1);
    this.told = new Float64Array(this.seats.length * CELLS).fill(-1);
    this.backs = new Array<Backs | undefined>(this.seats.length * CELLS);
  }

  /** The most replies the models can give. Openings written by us are not theirs. */
  get most(): number {
    return this.seats.reduce((sum, { row }) => sum + CELLS - Number(row.opening === 'scripted'), 0);
  }
  seatOf = (id: number) => this.index.get(id) ?? -1;

  private cell(id: number, number: number): number {
    const seat = this.seatOf(id);
    return seat < 0 || number < 0 || number >= CELLS ? -1 : seat * CELLS + number;
  }
  private isOurs = (cell: number) =>
    cell % CELLS === 0 && this.seats[Math.floor(cell / CELLS)]?.row.opening === 'scripted';

  say(id: number, number: number): void {
    const cell = this.cell(id, number);
    if (cell < 0 || this.arrived.has(cell)) return; // a stream that reconnects may repeat itself
    this.arrived.add(cell);
    this.waiting.push(cell);
  }

  label(id: number, number: number, backs: Backs): void {
    const cell = this.cell(id, number);
    if (cell < 0 || this.told[cell] !== -1) return;
    this.backs[cell] = backs;
    const seat = this.seatOf(id);
    const cells = this.unread.get(seat) ?? new Set();
    this.unread.set(seat, cells.add(cell));
  }

  get behind(): number {
    return this.waiting.length;
  }
  get unreadSeats(): number {
    return this.unread.size;
  }
  /** How many replies of this seat are there, shown or not. */
  repliesOf(seat: number): number {
    let count = 0;
    while (count < CELLS && this.arrived.has(seat * CELLS + count)) count++;
    return count;
  }

  private show(cell: number): void {
    this.said[cell] = this.clock;
    if (!this.isOurs(cell)) this.heard++;
    this.newest = Math.floor(cell / CELLS);
  }

  /** Lets time pass and returns the cells whose replies are shown now. */
  step(seconds: number): number[] {
    this.clock += seconds;
    if (this.waiting.length === 0) {
      this.owed = 0;
      return [];
    }
    this.owed += seconds * Math.max(SLOWEST, this.waiting.length / CATCH_UP);
    const now = this.waiting.splice(0, Math.floor(this.owed));
    this.owed -= now.length;
    now.forEach((cell) => this.show(cell));
    return now;
  }

  /** Shows every reply at once: when only the labels are of interest, or nobody wants to wait. */
  settle(): void {
    this.waiting.splice(0).forEach((cell) => {
      this.show(cell);
      this.said[cell] = -99; // long ago, so nothing flashes
    });
  }

  /** Whether this seat has labels nobody has seen, and whether one of them backs the wrong answer. */
  news(seat: number): 'none' | 'some' | 'wrong' {
    const cells = this.unread.get(seat);
    if (!cells) return 'none';
    return [...cells].some((cell) => this.backs[cell] === 'wrong') ? 'wrong' : 'some';
  }

  /** The light has reached this seat: its labels show, one after another from the inside. */
  light(seat: number): void {
    const cells = this.unread.get(seat);
    if (!cells) return;
    [...cells]
      .sort((a, b) => a - b)
      .forEach((cell, i) => {
        this.told[cell] = this.clock + i * LIGHT_GAP;
        this.read++;
      });
    this.unread.delete(seat);
  }
  lightAll(): void {
    [...this.unread.keys()].forEach((seat) => this.light(seat));
  }
}

const TURN = 9; // seconds for the light to go round once, without its stops
const BETWEEN = 1.9; // seconds of sweeping between two stops

/** The searchlight. It goes round, shows labels where it passes, and stops now and then to read. */
export class Beam {
  at = 0; // 0 to 1, clockwise from the top
  turned = 0;
  reading = -1; // the seat it has stopped at
  private since = 0;
  constructor(private readonly score: Score) {}

  /** Returns the seat it has just stopped at, or -1. */
  step(seconds: number): number {
    if (this.reading >= 0) return -1;
    const before = this.at;
    const next = before + seconds / TURN;
    this.since += seconds;
    let stop = -1;
    this.score.seats.forEach(({ at }, seat) => {
      const passed = (at >= before && at < next) || (next >= 1 && at < next - 1);
      if (!passed) return;
      const news = this.score.news(seat);
      if (news === 'none') return;
      if (this.since >= BETWEEN && (stop < 0 || news === 'wrong')) stop = seat;
      this.score.light(seat);
    });
    this.at = next % 1;
    this.turned += next - before;
    if (stop >= 0) this.stopAt(stop);
    return stop;
  }
  stopAt(seat: number): void {
    this.reading = seat;
    this.at = this.score.seats[seat]?.at ?? this.at;
  }
  goOn(): void {
    this.reading = -1;
    this.since = 0;
  }
}
