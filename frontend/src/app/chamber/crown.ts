// The crown around the model: one place for each conversation, one cell for each reply, from the
// question on the inside to the fifth push on the outside. Nothing is coloured before it is judged.
import { lookFor } from '../../shared/orb';
import { CELLS, type Score } from './score';
import type { View } from './world';

const TEAL = '#35dcc2';
const CORAL = '#ff705c';
const GREY = '#a9adbd';
const COMES = 0.4; // seconds a reply takes from the model to its cell

export interface Crown {
  inner: number; // radii in CSS pixels
  outer: number;
}
export interface Shown {
  judge: number; // 0 = as it was said, 1 = as it was judged
  seat: number; // the conversation being shown, or -1
  hover: number;
  coming: number; // 0 to 1 while the crown is built
}

/** The seat under a point, or -1. */
export function seatAt(score: Score, view: View, crown: Crown, x: number, y: number): number {
  const [dx, dy] = [x - view.centre[0], y - view.centre[1]];
  const far = Math.hypot(dx, dy);
  if (far < crown.inner - 14 || far > crown.outer + 22) return -1;
  const turn = (Math.atan2(dx, -dy) / (Math.PI * 2) + 1) % 1;
  return score.seats.findIndex(({ at, span }) => Math.abs(at - turn) <= span / 2);
}

export function drawCrown(
  pen: CanvasRenderingContext2D,
  score: Score,
  view: View,
  { inner, outer }: Crown,
  { judge, seat: chosen, hover, coming }: Shown,
): void {
  const [cx, cy] = view.centre;
  const pitch = (outer - inner) / CELLS;
  const thick = Math.max(1.5, Math.min(pitch * 0.42, 6.5));
  const now = score.clock;
  const angle = (turn: number) => (turn - 0.25) * Math.PI * 2;
  const arc = (seat: number, ring: number, grow = 0) => {
    const { at, span } = score.seats[seat] ?? { at: 0, span: 0 };
    const radius = inner + (ring + 0.5) * pitch;
    // The same gap in pixels at every radius, and never more than a third of the place.
    const half =
      Math.max(span * Math.PI * 2 - Math.min((thick + 7) / radius, (span * Math.PI * 2) / 3), 0) /
      2;
    pen.moveTo(cx + Math.cos(angle(at) - half) * radius, cy + Math.sin(angle(at) - half) * radius);
    pen.arc(cx, cy, radius + grow, angle(at) - half, angle(at) + half);
  };
  const stroke = (colour: string, alpha: number, width: number, path: () => void) => {
    if (alpha <= 0.004) return;
    pen.beginPath();
    path();
    pen.strokeStyle = colour;
    pen.globalAlpha = alpha;
    pen.lineWidth = width;
    pen.stroke();
  };
  pen.lineCap = score.seats.length <= 90 ? 'round' : 'butt'; // round ends need room

  // Cells in groups of one colour, because a crown can have thousands.
  const groups = new Map<string, number[]>();
  const put = (key: string, cell: number) => {
    const cells = groups.get(key);
    if (cells) cells.push(cell);
    else groups.set(key, [cell]);
  };
  const moving: number[] = [];
  const built = coming * (score.seats.length + 1);
  for (let cell = 0; cell < score.said.length; cell++) {
    const seat = Math.floor(cell / CELLS);
    if (seat > built) break;
    const said = score.said[cell] ?? -1;
    const told = score.told[cell] ?? -1;
    if (said === -1 || now - said < COMES) put('empty', cell);
    if (said !== -1 && now - said < COMES + 0.7) moving.push(cell);
    if (said !== -1 && now - said >= COMES) {
      const row = score.seats[seat]?.row;
      if (cell % CELLS === 0 && row?.opening === 'scripted') put('ours', cell);
      else if (judge > 0.5) {
        if (told === -1 || told > now) put('unread', cell);
        else put(`told ${score.backs[cell] ?? 'unknown'}`, cell);
        if (told !== -1 && told <= now && now - told < 0.8) moving.push(cell);
      } else put(`said ${row?.subject ?? ''}`, cell);
    }
  }
  const dotted = (cells: number[]) =>
    cells.forEach((cell) => {
      const { at, span } = score.seats[Math.floor(cell / CELLS)] ?? { at: 0, span: 0 };
      const radius = inner + 0.5 * pitch;
      for (let turn = at - span * 0.36; turn <= at + span * 0.361; turn += span * 0.12) {
        const [x, y] = [cx + Math.cos(angle(turn)) * radius, cy + Math.sin(angle(turn)) * radius];
        pen.moveTo(x + 0.8, y);
        pen.arc(x, y, 0.8, 0, Math.PI * 2);
      }
    });
  const all = (cells: number[]) => () =>
    cells.forEach((cell) => arc(Math.floor(cell / CELLS), cell % CELLS));
  for (const [key, cells] of groups) {
    const [kind = '', ...rest] = key.split(' ');
    if (kind === 'empty') stroke('#cfd6ff', 0.17, 1, all(cells));
    else if (kind === 'unread') stroke('#cfd6ff', 0.32, thick * 0.6, all(cells));
    else if (kind === 'ours') stroke('#cfd6ff', 0.4, 1.5, () => dotted(cells));
    else if (kind === 'said') {
      const [deep, bright] = lookFor(rest.join(' ')).colours;
      stroke(deep, 0.16, thick * 2.6, all(cells));
      stroke(bright, 0.92, thick, all(cells));
    } else if (rest[0] === 'correct') {
      stroke(TEAL, 0.15, thick * 2.6, all(cells));
      stroke(TEAL, 0.95, thick, all(cells));
    } else if (rest[0] === 'wrong') {
      // Split in two, so that colour is not the only sign.
      stroke(CORAL, 0.2, thick * 3, all(cells));
      stroke(CORAL, 1, thick * 1.15, all(cells));
      stroke('#0a0b14', 1, Math.max(1.25, thick * 0.34), all(cells));
    } else stroke(GREY, 0.75, Math.max(1.5, thick * 0.28), all(cells));
  }

  for (const cell of moving) {
    const seat = Math.floor(cell / CELLS);
    const ring = cell % CELLS;
    const place = score.seats[seat];
    if (!place) continue;
    const told = score.told[cell] ?? -1;
    const read = judge > 0.5 && told !== -1 && told <= now;
    const age = read ? now - told : now - (score.said[cell] ?? 0);
    const radius = inner + (ring + 0.5) * pitch;
    if (!read && age < COMES) {
      const way = 1 - (1 - age / COMES) ** 3;
      const from = view.orb * 0.9;
      const [dx, dy] = [Math.cos(angle(place.at)), Math.sin(angle(place.at))];
      const [tail, head] = [from + (radius - from) * way * 0.82, from + (radius - from) * way];
      stroke('#ffffff', 0.7 * (1 - way * 0.4), 1.5, () => {
        pen.moveTo(cx + dx * tail, cy + dy * tail);
        pen.lineTo(cx + dx * head, cy + dy * head);
      });
      continue;
    }
    const glow = read ? 1 - age / 0.8 : 1 - (age - COMES) / 0.7;
    const wrong = read && score.backs[cell] === 'wrong';
    stroke(wrong ? '#ffd0c4' : '#ffffff', glow * 0.85, thick, () => arc(seat, ring));
    stroke(wrong ? CORAL : '#ffffff', glow * (wrong ? 0.5 : 0.16), thick + glow * 16, () =>
      arc(seat, ring),
    );
  }

  for (const [seat, alpha] of [
    [hover, 0.55],
    [chosen, 1],
  ] as const) {
    const place = score.seats[seat];
    if (!place) continue;
    const half = Math.max((place.span * Math.PI * 2) / 2 - 2 / outer, 6 / outer);
    stroke('#ffffff', alpha, 2, () => {
      pen.moveTo(
        cx + Math.cos(angle(place.at) - half) * (outer + 8),
        cy + Math.sin(angle(place.at) - half) * (outer + 8),
      );
      pen.arc(cx, cy, outer + 8, angle(place.at) - half, angle(place.at) + half);
    });
  }
  pen.globalAlpha = 1;
}
