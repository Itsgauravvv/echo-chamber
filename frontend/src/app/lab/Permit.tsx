import { X } from 'lucide-react';
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { plural } from '../data/format';
import { dollars } from './draft';

export function Dialog(props: { title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-labelledby={id}
      onClose={props.onClose}
      className="finder m-auto w-[min(34rem,calc(100vw-2rem))] rounded-3xl border bg-surface p-6 text-ink shadow-3 md:p-8"
    >
      <div className="mb-4 flex items-start justify-between gap-4">
        <h2 id={id} className="display text-2xl">
          {props.title}
        </h2>
        <button
          className="control size-11 flex-none px-0"
          aria-label="Close"
          onClick={() => dialog.current?.close()}
        >
          <X size={18} aria-hidden="true" />
        </button>
      </div>
      {props.children}
    </dialog>
  );
}

export interface RealCalls {
  calls: number; // before retries
  left: number; // what the limit in .env still allows
  models: { name: string; calls: number; cost: number | null; notes: string[] }[];
}

/** The second yes before anything is sent to a real model. */
export function Permit(props: {
  of: RealCalls;
  busy: boolean;
  onYes: (most: number) => void;
  onNo: () => void;
}) {
  const { calls, left, models } = props.of;
  const [text, setText] = useState(String(Math.min(left, Math.ceil(calls * 1.1))));
  const most = /^\d+$/.test(text) ? Number(text) : 0;
  const fits = most >= 1 && most <= left;
  return (
    <Dialog title="This sends real calls" onClose={props.onNo}>
      <form
        className="grid gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          if (fits) props.onYes(most);
        }}
      >
        <ul className="grid gap-3">
          {models.map((m) => (
            <li key={m.name} className="rounded-2xl bg-sunken px-4 py-3">
              <p className="flex flex-wrap justify-between gap-x-4 font-medium">
                <span className="break-all">{m.name}</span>
                <span className="num">{plural(m.calls, 'call')}</span>
              </p>
              {m.cost !== null && (
                <p className="mt-1">
                  At most about <strong className="font-semibold">{dollars(m.cost)}</strong>, before
                  retries.
                </p>
              )}
              {m.notes.map((note) => (
                <p key={note} className="mt-1 text-sm text-ink-2">
                  {note}
                </p>
              ))}
            </li>
          ))}
        </ul>
        <label className="grid gap-1.5">
          <span className="font-medium">Stop after this many calls</span>
          <input
            type="text"
            inputMode="numeric"
            value={text}
            onChange={(event) => setText(event.target.value.trim())}
            aria-describedby="most"
            aria-invalid={!fits}
            className="num min-h-11 w-40 rounded-xl border border-line-2 bg-surface px-3.5"
          />
          <span id="most" className="text-sm text-ink-2">
            Retries count. The limit in .env allows {left.toLocaleString('en')}.
            {fits && most < calls && ' That is fewer than needed, so the run will pause there.'}
          </span>
        </label>
        <div className="flex flex-wrap justify-end gap-2.5">
          <button type="button" className="control" onClick={props.onNo}>
            Send nothing
          </button>
          <button className="control solid disabled:opacity-50" disabled={!fits || props.busy}>
            {fits ? `Send up to ${plural(most, 'call')}` : 'Send'}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
