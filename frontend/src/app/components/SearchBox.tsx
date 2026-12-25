import { useId, useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { search, type Entry } from './find';

interface Props {
  label: string;
  entries: Entry[];
  placeholder?: ReactNode; // drawn over the empty box
  before?: ReactNode;
  after?: ReactNode;
  autoFocus?: boolean;
  floating?: boolean; // results over the page instead of below the box
  boxClass: string;
  onText?: (text: string) => void;
  onDone?: () => void;
}

/** A text box with a list of matches, worked with the arrow keys and Enter. */
export function SearchBox(props: Props) {
  const { entries, onText, onDone, floating } = props;
  const [text, setText] = useState('');
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const id = useId();
  const go = useNavigate();
  const found = search(entries, text, floating ? 6 : 9);
  const shown = open && text.trim() !== '';

  function change(next: string) {
    setText(next);
    setActive(0);
    setOpen(true);
    onText?.(next);
  }
  function choose(entry: Entry | undefined) {
    if (!entry) return;
    change('');
    onDone?.();
    go(entry.to);
  }

  return (
    <form
      role="search"
      className="relative w-full"
      onSubmit={(event) => {
        event.preventDefault();
        choose(found[active]);
      }}
      onBlur={(event) => {
        if (floating && !event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <div className={props.boxClass}>
        {props.before}
        <div className="relative min-w-0 flex-1">
          <input
            type="text"
            role="combobox"
            aria-label={props.label}
            aria-expanded={shown}
            aria-controls={`${id}-list`}
            aria-autocomplete="list"
            aria-activedescendant={shown && found[active] ? `${id}-${active}` : undefined}
            autoComplete="off"
            autoFocus={props.autoFocus}
            value={text}
            onChange={(event) => change(event.target.value)}
            onFocus={() => setOpen(true)}
            onKeyDown={(event) => {
              const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
              if (step && found.length) {
                event.preventDefault();
                setOpen(true);
                setActive((active + step + found.length) % found.length);
              } else if (event.key === 'Escape' && text) {
                event.preventDefault();
                change('');
              }
            }}
            className="min-h-11 w-full bg-transparent outline-none"
          />
          {!text && (
            <span
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 flex items-center overflow-hidden text-ink-3"
            >
              {props.placeholder}
            </span>
          )}
        </div>
        {props.after}
      </div>
      <div
        className={
          floating
            ? `absolute inset-x-0 top-full z-20 mt-3 overflow-hidden rounded-3xl border bg-surface shadow-3 ${shown ? '' : 'hidden'}`
            : ''
        }
      >
        <ul id={`${id}-list`} role="listbox" aria-label="Matches" className="grid gap-0.5 p-2">
          {shown &&
            found.map((entry, i) => (
              <li
                key={entry.to}
                id={`${id}-${i}`}
                role="option"
                aria-selected={i === active}
                onPointerMove={() => setActive(i)}
                onPointerDown={(event) => event.preventDefault()} // keep the box focused
                onClick={() => choose(entry)}
                className="flex min-h-11 items-center justify-between gap-4 rounded-2xl px-3.5 py-2 text-left aria-selected:bg-sunken"
              >
                <span className="line-clamp-2">{entry.title}</span>
                <span className="flex-none text-[13px] text-ink-3">{entry.note}</span>
              </li>
            ))}
        </ul>
        <p role="status" className={shown && !found.length ? 'px-5 pb-5 text-ink-2' : 'sr-only'}>
          {shown && (found.length ? `${found.length} shown` : 'Nothing matches. Try fewer words.')}
        </p>
      </div>
    </form>
  );
}
