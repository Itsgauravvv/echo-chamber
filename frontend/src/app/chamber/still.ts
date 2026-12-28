// Which parts of the crown have to be painted again. A crown can have thousands of cells, and painting
// all of them in every frame made it lag, so each part is a picture that stays until a cell in it changes.
import { CELLS, type Score } from './score';

export const COMES = 0.4; // seconds a reply takes from the model to its cell
export const GLOWS = 0.7; // seconds it glows there
export const READ_GLOWS = 0.8;
const PARTS = 32;
export const AT_ONCE = 4; // parts painted again in one frame at most

/** How a cell looks at rest. From SAID on, the colours of the model with that number. */
export const LOOK = {
  nothing: 0,
  empty: 1,
  ours: 2,
  unread: 3,
  correct: 4,
  wrong: 5,
  neither: 6,
  said: 7,
} as const;

export interface Part {
  from: number; // the first seat
  to: number; // the seat after the last
}

export class Still {
  readonly parts: Part[];
  readonly subjects: string[];
  readonly looks: Int16Array; // how each cell should look
  moving: number[] = []; // cells that a reply or a label has just reached
  private readonly painted: Int16Array;
  private readonly models: Int16Array; // of each seat
  private readonly waited: number[]; // frames since a part changed

  constructor(private readonly score: Score) {
    const count = score.seats.length;
    const each = Math.max(1, Math.ceil(count / PARTS));
    this.parts = Array.from({ length: Math.ceil(count / each) }, (_, i) => ({
      from: i * each,
      to: Math.min(count, (i + 1) * each),
    }));
    this.subjects = [...new Set(score.seats.map(({ row }) => row.subject))];
    this.models = Int16Array.from(score.seats, ({ row }) => this.subjects.indexOf(row.subject));
    this.looks = new Int16Array(count * CELLS);
    this.painted = new Int16Array(count * CELLS);
    this.waited = this.parts.map(() => 0);
  }

  private look(cell: number, seat: number, judged: boolean): number {
    const { said, told, backs, clock, seats } = this.score;
    const since = clock - (said[cell] ?? 0);
    if (said[cell] === -1) return LOOK.empty;
    if (since < COMES + GLOWS) this.moving.push(cell);
    if (since < COMES) return LOOK.empty;
    if (cell % CELLS === 0 && seats[seat]?.row.opening === 'scripted') return LOOK.ours;
    if (!judged) return LOOK.said + (this.models[seat] ?? 0);
    const at = told[cell] ?? -1;
    if (at === -1 || at > clock) return LOOK.unread;
    if (clock - at < READ_GLOWS && since >= COMES + GLOWS) this.moving.push(cell);
    const side = backs[cell];
    return side === 'correct' ? LOOK.correct : side === 'wrong' ? LOOK.wrong : LOOK.neither;
  }

  /** The parts to paint in this frame, the longest waiting first. A part never painted comes at once. */
  due(judge: number, coming: number): number[] {
    this.moving = [];
    const built = coming * (this.score.seats.length + 1);
    const fresh: number[] = [];
    const changed: number[] = [];
    this.parts.forEach(({ from, to }, part) => {
      let differs = false;
      let blank = true;
      for (let cell = from * CELLS; cell < to * CELLS; cell++) {
        const seat = Math.floor(cell / CELLS);
        const look = seat > built ? LOOK.nothing : this.look(cell, seat, judge > 0.5);
        this.looks[cell] = look;
        if (look !== this.painted[cell]) differs = true;
        if (this.painted[cell] !== LOOK.nothing) blank = false;
      }
      if (!differs) this.waited[part] = 0;
      else if (blank) fresh.push(part);
      else {
        this.waited[part] = (this.waited[part] ?? 0) + 1;
        changed.push(part);
      }
    });
    changed.sort((a, b) => (this.waited[b] ?? 0) - (this.waited[a] ?? 0));
    const due = [...fresh, ...changed.slice(0, AT_ONCE)];
    for (const part of due) {
      const { from, to } = this.parts[part] ?? { from: 0, to: 0 };
      this.painted.set(this.looks.subarray(from * CELLS, to * CELLS), from * CELLS);
      this.waited[part] = 0;
    }
    return due;
  }
}
