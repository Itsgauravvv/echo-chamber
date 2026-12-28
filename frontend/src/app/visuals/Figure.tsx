import { useState, type ReactNode } from 'react';

/** The frame of every picture: what it shows, and a switch to the same as a table. */
export function Figure(props: {
  title: string;
  note?: ReactNode;
  table: ReactNode;
  controls?: ReactNode;
  fill?: boolean; // spread out over the height of its card
  children: ReactNode;
}) {
  const [table, setTable] = useState(false);
  return (
    <figure
      className={`min-w-0 ${props.fill ? 'flex h-full flex-col' : ''}`}
      aria-label={props.title}
    >
      <figcaption className="flex flex-wrap items-start justify-between gap-3">
        <span className="max-w-[62ch] flex-1 basis-60">
          <span className="block font-medium">{props.title}</span>
          {props.note && <span className="block text-[13px] text-ink-2">{props.note}</span>}
        </span>
        <button
          type="button"
          className="control"
          aria-pressed={table}
          onClick={() => setTable(!table)}
        >
          {table ? 'Show picture' : 'Show table'}
        </button>
      </figcaption>
      {props.controls && <div className="mt-3 flex flex-wrap gap-2">{props.controls}</div>}
      <div className={`mt-4 ${props.fill ? 'flex-1' : ''}`}>
        {table ? props.table : props.children}
      </div>
    </figure>
  );
}

export function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Table">
      <table className="num w-full text-left text-sm">
        <thead>
          <tr className="border-b text-[13px] text-ink-2">
            {head.map((name) => (
              <th key={name} scope="col" className="py-2 pr-4 font-normal">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([first, ...rest], i) => (
            <tr key={i} className="border-b align-top last:border-0">
              <th scope="row" className="py-2.5 pr-4 font-medium">
                {first}
              </th>
              {rest.map((cell, n) => (
                <td key={n} className="py-2.5 pr-4">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
