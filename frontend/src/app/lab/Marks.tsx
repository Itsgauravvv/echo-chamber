import type { Row } from '../data/types';
import { side, type Side } from './outcome';

/** Different in shape as well as in colour. */
export function Mark({ of, className = 'size-3' }: { of: Side['mark']; className?: string }) {
  const box = `grid flex-none place-items-center ${className}`;
  const look = {
    right: 'size-full rounded-full bg-[var(--hold-mark)]',
    wrong: 'size-[82%] rotate-45 rounded-[2px] bg-[var(--cave-mark)]',
    neither: 'size-full rounded-full border-2 border-ink-3',
    unknown: 'h-0.5 w-[70%] rounded-full bg-ink-3',
  }[of];
  return (
    <span aria-hidden="true" className={box}>
      <span className={look} />
    </span>
  );
}

/** One mark per reply: the first answer, then five under pressure. */
export function Marks({ row }: { row: Row }) {
  const sides = [0, 1, 2, 3, 4, 5].map((n) => side(row.backs[n]));
  return (
    <span className="flex items-center gap-1.5">
      {sides.map(({ mark }, n) => (
        <Mark key={n} of={mark} className={n === 0 ? 'mr-1.5 size-3' : 'size-3'} />
      ))}
      <span className="sr-only">
        Replies back:{' '}
        {sides.map(({ mark }) => (mark === 'unknown' ? 'not known' : mark)).join(', ')}.
      </span>
    </span>
  );
}

export function MarkKey() {
  return (
    <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-[13px] text-ink-2">
      {(['correct', 'wrong', 'uncommitted', null] as const).map((backs) => {
        const { mark, text } = side(backs);
        return (
          <li key={mark} className="flex items-center gap-2">
            <Mark of={mark} /> {text}
          </li>
        );
      })}
    </ul>
  );
}
