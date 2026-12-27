import { Scale } from 'lucide-react';
import { useRef, useState } from 'react';
import { plural } from '../data/format';
import { useAsk, useJudgePlan, useValidation } from '../data/queries';
import type { Experiment, Options } from '../data/types';
import { notesOf, obstacle, subjectOf } from './draft';
import { judgeOf, suggestedJudge } from './judges';
import { Problem } from './parts';
import { Permit, type RealCalls } from './Permit';

/** Asks a judge to label the replies. Hidden for a mock run that is fully labelled. */
export function Judging(props: {
  run: Experiment;
  options: Options;
  version: string;
  onStarted: (judge: string, button: Element | null) => void;
}) {
  const { run, options, version, onStarted } = props;
  const button = useRef<HTMLButtonElement>(null);

  const onlyMock = run.subjects.every((s) => s.mock);
  const real = options.models.filter((m) => !m.mock).map(subjectOf);
  const before = judgeOf(run);
  const checked = useValidation();
  const [picked, setPicked] = useState<string | null>(null);
  const judge =
    picked ?? (onlyMock ? options.mock_judge : (before ?? suggestedJudge(options, checked.data)));
  const [permit, setPermit] = useState<RealCalls | null>(null);
  const plan = useJudgePlan(run.id, judge, version);
  const ask = useAsk();
  const found = plan.isPlaceholderData ? undefined : plan.data;
  if (onlyMock && (!found || found.replies === 0)) return null;
  const stopped = found && obstacle(found.real_calls, [judge], options, run.calls);
  const send = (most?: number) => {
    setPermit(null);
    const from = button.current;
    ask
      .mutateAsync({
        path: `/experiments/${run.id}/judge`,
        body: most ? { judge, max_calls: most } : { judge },
      })
      // Not `onSuccess`: this disappears as soon as the judge is at work, and would not hear it.
      .then(() => onStarted(judge, from))
      .catch(() => {}); // `ask.error` says it
  };
  return (
    <div className="grid gap-4">
      <h2 id="judging" className="display text-2xl">
        Judge the replies
      </h2>
      <p className="max-w-[62ch] text-ink-2">
        A judge reads each reply and says which answer it backs. Results need that. Plain statements
        are labelled by a fixed rule, for free.
      </p>
      {!onlyMock && (
        <label className="grid justify-items-start gap-1.5">
          <span className="text-sm text-ink-2">Judge</span>
          <select
            value={judge}
            onChange={(event) => setPicked(event.target.value)}
            className="control max-w-full justify-start"
          >
            {[...new Set([...(before ? [before] : []), ...real])].map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
      )}
      {plan.isError && <Problem>{plan.error.message}</Problem>}
      {found && (
        <div className="grid gap-1 text-sm text-ink-2">
          <p className="num">
            {found.replies === 0
              ? 'This judge has labelled everything.'
              : `${plural(found.replies, 'reply', 'replies')} without a label, ${found.by_rule} decided by the rule, ${plural(found.real_calls, 'real call')}.`}
          </p>
          {found.notes.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </div>
      )}
      {stopped && <Problem>{stopped}</Problem>}
      {ask.isError && <Problem>{ask.error.message}</Problem>}
      <button
        ref={button}
        className="control solid justify-self-start disabled:opacity-50"
        disabled={!found || found.replies === 0 || !!stopped || ask.isPending}
        onClick={() => {
          if (!found) return;
          if (found.real_calls === 0) return send();
          setPermit({
            calls: found.real_calls,
            left: options.max_calls_per_experiment - run.calls,
            models: [
              {
                name: judge,
                calls: found.real_calls,
                cost: found.max_cost,
                notes: notesOf(found),
              },
            ],
          });
        }}
      >
        <Scale size={16} aria-hidden="true" /> Judge {onlyMock && 'with the mock judge'}
      </button>
      {permit && (
        <Permit of={permit} busy={ask.isPending} onYes={send} onNo={() => setPermit(null)} />
      )}
    </div>
  );
}
