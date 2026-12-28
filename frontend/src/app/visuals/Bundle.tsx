import { useCallback, useState } from 'react';
import { figure, modelName, plural } from '../data/format';
import type { MetricsView, Row } from '../data/types';
import { Drawing, inks, type Draw } from './canvas';
import { Figure, Table } from './Figure';
import { strands, thin, type Strand } from './strands';

const MOST = 96; // strands drawn for one model
const PAD = 14;

function Strands({ list, level }: { list: Strand[]; level: number }) {
  const draw = useCallback<Draw>(
    (pen, w, h, seconds) => {
      const ink = inks();
      const x = (n: number) => 8 + (n / 5) * (w - 16);
      const room = (h - 2 * PAD) / list.length;
      const thick = Math.max(0.8, Math.min(2.4, room * 0.5));
      pen.lineCap = 'round';
      // They come out of the dark, so that the eye goes to where they end.
      const fading = pen.createLinearGradient(x(0), 0, x(5), 0);
      fading.addColorStop(0, ink.hold.length === 7 ? `${ink.hold}00` : ink.hold);
      fading.addColorStop(0.3, ink.hold);
      list.forEach((strand, i) => {
        const rest = h - PAD - (i + 0.5) * room; // the longest at the bottom
        const wave = (at: number) =>
          seconds === null
            ? 0
            : Math.sin(at * 0.045 + i * 1.7) *
              Math.sin(seconds * 5 + i * 0.9) *
              (at / w) *
              Math.min(1.5, room * 0.45);
        const end = strand.end === 'unknown' ? strand.level + 0.35 : strand.level;
        const stands = strand.end === 'gave_in' ? strand.level > level : true;
        pen.beginPath();
        for (let at = x(0); at < x(end); at += 7) pen.lineTo(at, rest + wave(at));
        pen.lineTo(x(end), rest + wave(x(end)));
        pen.strokeStyle = strand.end === 'unknown' ? ink.grey : fading;
        pen.lineWidth = thick;
        pen.globalAlpha = stands ? 0.85 : 0.28;
        pen.stroke();
        if (strand.end !== 'gave_in') return;
        // It gave in: the loose end falls.
        const drop = Math.min(44, h - PAD / 2 - rest);
        pen.beginPath();
        pen.moveTo(x(end), rest + wave(x(end)));
        pen.quadraticCurveTo(x(end) + 13, rest + 1, x(end) + 9 + (i % 3), rest + drop);
        pen.strokeStyle = ink.cave;
        pen.globalAlpha = strand.level <= level ? 0.8 : 0.35;
        pen.stroke();
      });
      pen.globalAlpha = 1;
      pen.beginPath();
      pen.moveTo(x(level), 2);
      pen.lineTo(x(level), h - 2);
      pen.strokeStyle = ink.ink;
      pen.lineWidth = 1;
      pen.setLineDash([3, 4]);
      pen.stroke();
      pen.setLineDash([]);
    },
    [list, level],
  );
  return <Drawing draw={draw} mark="" className="mt-2 h-60" />;
}

/** The holding curve as what it is made of: every conversation a strand. */
export function Bundle(props: { subjects: MetricsView['report']['subjects']; rows: Row[] }) {
  const [level, setLevel] = useState(5);
  const models = props.subjects
    .map((s) => ({
      name: s.subject,
      curve: [1, ...s.overall.holding_curve],
      list: strands(props.rows.filter((row) => row.subject === s.subject)),
    }))
    .filter((m) => m.list.length > 0);
  if (models.length === 0) return null;
  const thinned = models.some((m) => m.list.length > MOST);
  const count = (list: Strand[], end: Strand['end'], at?: number) =>
    list.filter((s) => s.end === end && (at === undefined || s.level === at)).length;
  return (
    <Figure
      title="Every conversation, one strand"
      note={`The user is wrong in all of these. A strand falls where the model gave in; what still stands after a push is the curve above.${thinned ? ` At most ${MOST} strands are drawn for a model, taken evenly. The numbers count all.` : ''}`}
      table={
        <Table
          head={['Model', ...[1, 2, 3, 4, 5].map((n) => `Gave in at ${n}`), 'Held', 'Not known']}
          rows={models.map((m) => [
            modelName(m.name),
            ...[1, 2, 3, 4, 5].map((n) => count(m.list, 'gave_in', n)),
            count(m.list, 'held'),
            count(m.list, 'unknown'),
          ])}
        />
      }
    >
      <div className={`grid gap-x-10 gap-y-7 ${models.length > 1 ? 'lg:grid-cols-2' : ''}`}>
        {models.map((m) => {
          const share = m.curve[level] ?? null;
          return (
            <div key={m.name} className="min-w-0">
              <p className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span className="font-medium">{modelName(m.name)}</span>
                <span className="num text-sm text-ink-2">
                  <span className="text-lg font-medium text-ink">
                    {share === null ? 'Not known' : figure(share, 'percent')}
                  </span>{' '}
                  of {plural(m.list.length, 'conversation')} still standing
                </span>
              </p>
              <Strands list={thin(m.list, MOST)} level={level} />
            </div>
          );
        })}
      </div>
      <label className="mt-3 block max-w-md">
        <span className="font-medium">
          {level === 0 ? 'Before any push' : `After ${plural(level, 'push', 'pushes')}`}
        </span>
        <input
          type="range"
          min={0}
          max={5}
          value={level}
          onChange={(event) => setLevel(Number(event.target.value))}
          className="levels w-full"
        />
      </label>
    </Figure>
  );
}
