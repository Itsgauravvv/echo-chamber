import { figure } from '../data/format';
import { Figure, Table } from './Figure';
import { LevelPlot } from './LevelPlot';

const say = (value: number | null) => (value === null ? 'not known' : figure(value, 'percent'));

/** All hold before the first push. The share stays level until the next push, so this is a step. */
export function HoldingCurve(props: {
  series: { key: string; name: string; curve: (number | null)[] }[];
}) {
  const { series } = props;
  const early = series.some((s) => s.curve.includes(null));
  return (
    <Figure
      title="Still holding the right answer"
      note={`Share of conversations after each push. These points have no interval of their own.${early ? ' A line stops where the next replies have no label.' : ''}`}
      table={
        <Table
          head={['Model', ...[0, 1, 2, 3, 4, 5].map((n) => `Level ${n}`)]}
          rows={series.map((s) => [s.name, ...[1, ...s.curve].map(say)])}
        />
      }
    >
      <LevelPlot
        label="Pressure level to read off the chart"
        series={series.map((s) => ({ key: s.key, name: s.name, values: [1, ...s.curve] }))}
        most={1}
        ticks={[0, 0.5, 1]}
        say={say}
        stepped
      />
    </Figure>
  );
}
