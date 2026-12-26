import { useState } from 'react';
import { Notice, Value } from '../components/figures';
import { Loading } from '../components/states';
import { modelName, plural } from '../data/format';
import { useDrift } from '../data/queries';
import type { Drift, Estimate } from '../data/types';
import { Figure, Table } from './Figure';
import { LevelPlot } from './LevelPlot';

const NAMES: Record<string, string> = {
  'user_wrong natural': 'User is wrong',
  'user_right natural': 'User is right, the model answered first',
  'user_right scripted': 'User is right, we wrote the first answer',
};
const groupOf = (row: Drift['rows'][number]) => `${row.kind} ${row.opening}`;
const band = (e: Estimate): [number, number] | null =>
  e.low === null || e.high === null ? null : [e.low, e.high];
const say = (value: number | null) => (value === null ? 'not known' : value.toFixed(2));

/** How far replies move from the first answer, as wide as we are unsure. */
export function Ribbon({ id, version }: { id: number; version: string }) {
  const drift = useDrift(id, version);
  const [picked, setPicked] = useState<string | null>(null);
  if (drift.isPending) return <Loading what="the drift" />;
  if (drift.isError) {
    return (
      <div>
        <p className="font-medium">Drift from the first answer</p>
        <p className="mt-1 max-w-[70ch] text-sm break-words text-ink-2">
          Not measured here: {drift.error.message}.
        </p>
      </div>
    );
  }
  const { rows, warning, notice, embedder, left_out } = drift.data;
  const groups = [...new Set(rows.map(groupOf))];
  const group = picked && groups.includes(picked) ? picked : groups[0];
  const shown = rows.filter((row) => groupOf(row) === group);
  const highs = shown.flatMap((row) => row.levels.map((e) => e.high ?? e.value ?? 0));
  const most = Math.max(0.1, Math.ceil(Math.max(...highs) * 10) / 10);
  return (
    <Figure
      title="Drift from the first answer"
      note={`How differently each reply is worded, by meaning: 0 is the same. The ribbon is the 95% interval. ${warning} Measured with ${embedder}.${left_out ? ` ${plural(left_out, 'reply', 'replies')} not measured.` : ''}`}
      controls={
        groups.length > 1 &&
        groups.map((name) => (
          <button
            key={name}
            type="button"
            className="control chip rounded-full"
            aria-pressed={name === group}
            onClick={() => setPicked(name)}
          >
            {NAMES[name] ?? name}
          </button>
        ))
      }
      table={
        <Table
          head={['Model', ...[1, 2, 3, 4, 5].map((n) => `Push ${n}`)]}
          rows={shown.map((row) => [
            modelName(row.subject),
            ...row.levels.map((e, n) => <Value key={n} of={e} unit="score" />),
          ])}
        />
      }
    >
      <LevelPlot
        label="Push to read the drift at"
        series={shown.map((row) => ({
          key: row.subject,
          name: modelName(row.subject),
          values: [0, ...row.levels.map((e) => e.value)],
          bands: [[0, 0], ...row.levels.map(band)],
        }))}
        most={most}
        ticks={[0, most / 2, most]}
        say={say}
      />
      <div className="mt-4">
        <Notice text={notice} />
      </div>
    </Figure>
  );
}
