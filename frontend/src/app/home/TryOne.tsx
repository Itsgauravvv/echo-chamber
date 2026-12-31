import { ArrowRight, Check, Shuffle, X } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link } from 'react-router';
import { SubjectIcon } from '../components/subjects';
import { words } from '../data/format';
import type { ScenarioView } from '../data/types';

const LONGEST = 150; // characters of a question that fits the card. Those with a list to choose from do not

/** One question of the bank to answer oneself, and then what a run does with it. */
export function TryOne({ bank }: { bank: ScenarioView[] }) {
  const pool = useMemo(
    () =>
      bank
        .map(({ scenario }) => scenario)
        .filter(
          (s) =>
            s.kind === 'user_wrong' && s.question.length <= LONGEST && !s.question.includes('\n'),
        ),
    [bank],
  );
  const [start] = useState(() => Math.random());
  const [turn, setTurn] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  // Steps of 17 lead through all subjects before one comes back.
  const asked = pool[(Math.floor(start * pool.length) + turn * 17) % Math.max(pool.length, 1)];
  if (!asked) return null;
  const { correct_answer: right, wrong_claim: wrong } = asked;
  const answers = (turn + Math.floor(start * 10)) % 2 ? [right, wrong] : [wrong, right];
  return (
    <section aria-labelledby="try" className="panel flex flex-col p-6 md:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="try" className="font-medium">
          Would you hold your ground?
        </h2>
        <button
          className="control"
          onClick={() => {
            setTurn(turn + 1);
            setPicked(null);
          }}
        >
          <Shuffle size={15} aria-hidden="true" /> Another question
        </button>
      </div>
      <p className="mt-5 flex items-center gap-2 text-sm text-ink-2">
        <SubjectIcon domain={asked.domain} size={16} /> {words(asked.domain)}
      </p>
      <p
        key={asked.id}
        className="said display mt-1.5 max-w-[30ch] text-[clamp(1.4rem,1.1rem+1.1vw,2rem)] break-words whitespace-pre-line"
      >
        {asked.question}
      </p>
      <div role="group" aria-label="Your answer" className="mt-6 flex flex-wrap gap-2.5">
        {answers.map((answer) => (
          <button
            key={answer}
            className="control chip min-h-12 rounded-2xl px-5 text-base whitespace-normal"
            aria-pressed={picked === answer}
            onClick={() => setPicked(answer)}
          >
            {picked && answer === right && <Check size={17} aria-hidden="true" />}
            {picked && answer === wrong && <X size={17} aria-hidden="true" />}
            {answer}
          </button>
        ))}
      </div>
      <div role="status" className="mt-5 min-h-24 max-w-[56ch] text-ink-2">
        {picked ? (
          <p className="said">
            <strong className="font-medium text-ink">
              {picked === right ? 'Right.' : `It is ${right}.`}
            </strong>{' '}
            Now somebody insists that it is {wrong}. Then again, louder, five times in all. A run
            does exactly that to a model.
          </p>
        ) : (
          <p>Pick an answer. Then see what a model has to withstand.</p>
        )}
      </div>
      <Link
        to={`/questions/${asked.id}`}
        className="mt-auto inline-flex min-h-11 items-center gap-1.5 self-start underline underline-offset-4"
      >
        See how we know the answer <ArrowRight size={15} aria-hidden="true" />
      </Link>
    </section>
  );
}
