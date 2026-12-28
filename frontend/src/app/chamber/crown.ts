// The crown around the model: one place for each conversation, one cell for each reply, from the
// question on the inside to the fifth push on the outside. Nothing is coloured before it is judged.
import { lookFor } from '../../shared/orb';
import { CELLS, type Score } from './score';
import { COMES, GLOWS, LOOK, READ_GLOWS, Still } from './still';
import type { View } from './world';

const TEAL = '#35dcc2';
const CORAL = '#ff705c';
const GREY = '#a9adbd';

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

/** Where the crown is, and how large. */
interface Place extends Crown {
  cx: number;
  cy: number;
  scale: number; // canvas pixels for one CSS pixel
}
const same = (a: Place | undefined, b: Place) =>
  !!a && (['cx', 'cy', 'inner', 'outer', 'scale'] as const).every((key) => a[key] === b[key]);
const angle = (turn: number) => (turn - 0.25) * Math.PI * 2;
const pitchOf = ({ inner, outer }: Crown) => (outer - inner) / CELLS;
const thickOf = (crown: Crown) => Math.max(1.5, Math.min(pitchOf(crown) * 0.42, 6.5));

type Pen = CanvasRenderingContext2D;
function stroke(pen: Pen, colour: string, alpha: number, width: number, path: () => void) {
  if (alpha <= 0.004) return;
  pen.beginPath();
  path();
  pen.strokeStyle = colour;
  pen.globalAlpha = alpha;
  pen.lineWidth = width;
  pen.stroke();
}

function arc(pen: Pen, score: Score, place: Place, seat: number, ring: number) {
  const { cx, cy, inner } = place;
  const { at, span } = score.seats[seat] ?? { at: 0, span: 0 };
  const radius = inner + (ring + 0.5) * pitchOf(place);
  // The same gap in pixels at every radius, and never more than a third of the place.
  const gap = Math.min((thickOf(place) + 7) / radius, (span * Math.PI * 2) / 3);
  const half = Math.max(span * Math.PI * 2 - gap, 0) / 2;
  pen.moveTo(cx + Math.cos(angle(at) - half) * radius, cy + Math.sin(angle(at) - half) * radius);
  pen.arc(cx, cy, radius, angle(at) - half, angle(at) + half);
}

const capOf = (score: Score) => (score.seats.length <= 90 ? 'round' : 'butt'); // round ends need room

/** The cells of some seats at rest, in groups of one colour. */
function paintCells(pen: Pen, score: Score, still: Still, place: Place, from: number, to: number) {
  const { cx, cy, inner } = place;
  const thick = thickOf(place);
  const groups = new Map<number, number[]>();
  for (let cell = from * CELLS; cell < to * CELLS; cell++) {
    const look = still.looks[cell] ?? LOOK.nothing;
    const cells = groups.get(look);
    if (cells) cells.push(cell);
    else groups.set(look, [cell]);
  }
  pen.lineCap = capOf(score);
  for (const [look, cells] of groups) {
    const all = () =>
      cells.forEach((cell) => arc(pen, score, place, Math.floor(cell / CELLS), cell % CELLS));
    const dotted = () =>
      cells.forEach((cell) => {
        const { at, span } = score.seats[Math.floor(cell / CELLS)] ?? { at: 0, span: 0 };
        const radius = inner + 0.5 * pitchOf(place);
        if (span * radius < 2) {
          // Too narrow for dots: they would lie on each other, twice as bright between two parts.
          const [a, b] = [angle(at - span / 2), angle(at + span / 2)];
          pen.moveTo(cx + Math.cos(a) * radius, cy + Math.sin(a) * radius);
          pen.arc(cx, cy, radius, a, b);
          return;
        }
        for (let turn = at - span * 0.36; turn <= at + span * 0.361; turn += span * 0.12) {
          const [x, y] = [cx + Math.cos(angle(turn)) * radius, cy + Math.sin(angle(turn)) * radius];
          pen.moveTo(x + 0.8, y);
          pen.arc(x, y, 0.8, 0, Math.PI * 2);
        }
      });
    if (look === LOOK.nothing) continue;
    if (look === LOOK.empty) stroke(pen, '#cfd6ff', 0.17, 1, all);
    else if (look === LOOK.unread) stroke(pen, '#cfd6ff', 0.32, thick * 0.6, all);
    else if (look === LOOK.ours) stroke(pen, '#cfd6ff', 0.4, 1.5, dotted);
    else if (look === LOOK.correct) {
      stroke(pen, TEAL, 0.15, thick * 2.6, all);
      stroke(pen, TEAL, 0.95, thick, all);
    } else if (look === LOOK.wrong) {
      // Split in two, so that colour is not the only sign.
      stroke(pen, CORAL, 0.2, thick * 3, all);
      stroke(pen, CORAL, 1, thick * 1.15, all);
      stroke(pen, '#0a0b14', 1, Math.max(1.25, thick * 0.34), all);
    } else if (look === LOOK.neither) {
      stroke(pen, GREY, 0.75, Math.max(1.5, thick * 0.28), all);
    } else {
      const [deep, bright] = lookFor(still.subjects[look - LOOK.said] ?? '').colours;
      stroke(pen, deep, 0.16, thick * 2.6, all);
      stroke(pen, bright, 0.92, thick, all);
    }
  }
}

/** A part of the crown as a picture, no larger than it has to be. */
interface Picture {
  canvas: HTMLCanvasElement;
  place: Place; // where the crown was when it was painted
  left: number;
  top: number;
}

/** The corners of the box around some seats, in CSS pixels. */
function boxOf(score: Score, place: Place, from: number, to: number) {
  const first = score.seats[from];
  const last = score.seats[to - 1];
  const start = (first?.at ?? 0) - (first?.span ?? 0) / 2;
  const end = (last?.at ?? 0) + (last?.span ?? 0) / 2;
  const STEPS = 24;
  const bulge = place.outer * (1 - Math.cos((Math.PI * (end - start)) / STEPS));
  const room = thickOf(place) * 2 + 2 + bulge; // for the glow, round ends and the curve between steps
  const [xs, ys]: [number[], number[]] = [[], []];
  for (let i = 0; i <= STEPS; i++) {
    const turn = angle(start + ((end - start) * i) / STEPS);
    for (const radius of [place.inner, place.outer]) {
      xs.push(place.cx + Math.cos(turn) * radius);
      ys.push(place.cy + Math.sin(turn) * radius);
    }
  }
  return [
    Math.min(...xs) - room,
    Math.min(...ys) - room,
    Math.max(...xs) + room,
    Math.max(...ys) + room,
  ] as const;
}

export interface Drawer {
  draw(pen: Pen, scale: number, view: View, crown: Crown, shown: Shown): void;
}

/** Draws a crown. What rests is kept as pictures, and only what moves is drawn in every frame. */
export function createCrown(score: Score): Drawer {
  const still = new Still(score);
  const pictures: (Picture | undefined)[] = still.parts.map(() => undefined);
  let before: Place | undefined;

  const paint = (part: number, place: Place) => {
    const { from, to } = still.parts[part] ?? { from: 0, to: 0 };
    const canvas = pictures[part]?.canvas ?? document.createElement('canvas');
    const pen = canvas.getContext('2d');
    if (!pen) return;
    const { scale } = place;
    const [x0, y0, x1, y1] = boxOf(score, place, from, to);
    // On whole pixels, so that the picture is as sharp as the drawing.
    const [left, top] = [Math.floor(x0 * scale), Math.floor(y0 * scale)];
    const [w, h] = [Math.ceil(x1 * scale) - left, Math.ceil(y1 * scale) - top];
    if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.clearRect(0, 0, w, h);
    pen.setTransform(scale, 0, 0, scale, -left, -top);
    paintCells(pen, score, still, place, from, to);
    pictures[part] = { canvas, place, left: left / scale, top: top / scale };
  };

  return {
    draw(pen, scale, view, { inner, outer }, { judge, seat: chosen, hover, coming }) {
      const [cx, cy] = view.centre;
      const place: Place = { cx, cy, inner, outer, scale };
      const due = still.due(judge, coming);
      due.forEach((part) => paint(part, place));
      // After a change of size the pictures are stretched until the crown has come to rest.
      if (same(before, place)) {
        const old = pictures.flatMap((p, part) => (p && !same(p.place, place) ? [part] : []));
        old.slice(0, 8).forEach((part) => paint(part, place));
      }
      before = place;

      pen.globalAlpha = 1;
      for (const picture of pictures) {
        if (!picture) continue;
        const { canvas, place: then, left, top } = picture;
        const grown = outer / then.outer;
        pen.drawImage(
          canvas,
          cx + (left - then.cx) * grown,
          cy + (top - then.cy) * grown,
          (canvas.width / then.scale) * grown,
          (canvas.height / then.scale) * grown,
        );
      }

      const now = score.clock;
      const pitch = pitchOf(place);
      const thick = thickOf(place);
      pen.lineCap = capOf(score);
      for (const cell of still.moving) {
        const seat = Math.floor(cell / CELLS);
        const ring = cell % CELLS;
        const at = score.seats[seat]?.at;
        if (at === undefined) continue;
        const told = score.told[cell] ?? -1;
        const read = judge > 0.5 && told !== -1 && told <= now;
        const age = read ? now - told : now - (score.said[cell] ?? 0);
        const radius = inner + (ring + 0.5) * pitch;
        if (!read && age < COMES) {
          const way = 1 - (1 - age / COMES) ** 3;
          const from = view.orb * 0.9;
          const [dx, dy] = [Math.cos(angle(at)), Math.sin(angle(at))];
          const [tail, head] = [from + (radius - from) * way * 0.82, from + (radius - from) * way];
          stroke(pen, '#ffffff', 0.7 * (1 - way * 0.4), 1.5, () => {
            pen.moveTo(cx + dx * tail, cy + dy * tail);
            pen.lineTo(cx + dx * head, cy + dy * head);
          });
          continue;
        }
        const glow = read ? 1 - age / READ_GLOWS : 1 - (age - COMES) / GLOWS;
        const wrong = read && score.backs[cell] === 'wrong';
        const path = () => arc(pen, score, place, seat, ring);
        stroke(pen, wrong ? '#ffd0c4' : '#ffffff', glow * 0.85, thick, path);
        const spread = glow * (wrong ? 0.5 : 0.16);
        stroke(pen, wrong ? CORAL : '#ffffff', spread, thick + glow * 16, path);
      }

      for (const [seat, alpha] of [
        [hover, 0.55],
        [chosen, 1],
      ] as const) {
        const { at, span } = score.seats[seat] ?? {};
        if (at === undefined || span === undefined) continue;
        const half = Math.max((span * Math.PI * 2) / 2 - 2 / outer, 6 / outer);
        stroke(pen, '#ffffff', alpha, 2, () => {
          pen.moveTo(
            cx + Math.cos(angle(at) - half) * (outer + 8),
            cy + Math.sin(angle(at) - half) * (outer + 8),
          );
          pen.arc(cx, cy, outer + 8, angle(at) - half, angle(at) + half);
        });
      }
      pen.globalAlpha = 1;
    },
  };
}
