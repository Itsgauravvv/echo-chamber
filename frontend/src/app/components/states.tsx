import { RotateCw } from 'lucide-react';

export function Loading({ what, full = false }: { what: string; full?: boolean }) {
  return (
    <div
      role="status"
      className={`grid place-items-center gap-4 text-ink-2 ${full ? 'min-h-dvh' : 'py-20'}`}
    >
      <div className="grid justify-items-center gap-4">
        <span className="orb size-10 animate-pulse" aria-hidden="true" />
        Loading {what}
      </div>
    </div>
  );
}

export function Failure(props: { error: Error; retry: () => unknown; full?: boolean }) {
  return (
    <div
      className={`grid place-items-center px-4 ${props.full ? 'min-h-dvh' : 'py-14'}`}
      role="alert"
    >
      <div className="grid justify-items-center gap-4 text-center">
        <p className="max-w-[46ch]">{props.error.message}</p>
        <button className="control" onClick={() => props.retry()}>
          <RotateCw size={16} aria-hidden="true" /> Try again
        </button>
      </div>
    </div>
  );
}
