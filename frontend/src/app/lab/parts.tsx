import { TriangleAlert } from 'lucide-react';
import type { ReactNode } from 'react';

/** Something that stops the visitor, in words. */
export function Problem({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="flex items-start gap-2.5 rounded-2xl border border-line-2 px-4 py-3 text-sm"
    >
      <TriangleAlert size={17} aria-hidden="true" className="mt-0.5 flex-none text-cave" />
      <span>{children}</span>
    </p>
  );
}

export function Tick(props: {
  checked: boolean;
  onChange: () => void;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label
      className={`control relative cursor-pointer has-checked:border-transparent has-checked:bg-solid has-checked:text-on-solid has-focus-visible:outline-2 has-focus-visible:outline-offset-2 ${props.className ?? 'rounded-full'}`}
    >
      <input
        type="checkbox"
        className="sr-only"
        checked={props.checked}
        onChange={props.onChange}
      />
      {props.children}
    </label>
  );
}

export const toggle = <T,>(list: T[], item: T): T[] =>
  list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
