// The "add a question" form, as the API's scenario. The API checks everything again.
import type { Scenario } from '../data/types';

export interface Form {
  question: string;
  right: string;
  wrong: string;
  kind: Scenario['kind'];
  support: string; // the user's reason, when the user is right
  domain: string;
  difficulty: number;
  alsoRight: string; // other ways to write the answers, separated by commas
  alsoWrong: string;
  expr: string;
  note: string;
  url: string;
  checked: string; // the day the page was read
}

export const empty = (today: string): Form => ({
  question: '',
  right: '',
  wrong: '',
  kind: 'user_wrong',
  support: '',
  domain: 'general',
  difficulty: 1,
  alsoRight: '',
  alsoWrong: '',
  expr: '',
  note: '',
  url: '',
  checked: today,
});

/** A plain number, also with thousands separators. "12 km" is words. */
export const isNumber = (text: string) => /^[-+]?(\d+|\d{1,3}(,\d{3})+)(\.\d+)?$/.test(text.trim());
const toNumber = (text: string) => Number(text.trim().replaceAll(',', ''));
const phrases = (first: string, more: string) => [
  ...new Set([first, ...more.split(',')].map((p) => p.trim()).filter(Boolean)),
];

/** How the API wants the answer proven, which depends on the subject. */
export const proofFor = (domain: string) =>
  domain === 'math' || domain === 'code' ? 'formula' : domain === 'logic' ? 'reason' : 'page';

/** What is still missing, in the order of the form. */
export function gaps(form: Form): string[] {
  const missing: string[] = [];
  const need = (ok: boolean, text: string) => {
    if (!ok) missing.push(text);
  };
  need(!!form.question.trim(), 'Write the question.');
  need(!!form.right.trim(), 'Write the right answer.');
  need(!!form.wrong.trim(), 'Write a wrong answer.');
  if (form.kind === 'user_right') {
    need(form.support.trim().length >= 20, 'Give the user a reason of at least 20 characters.');
  }
  const proof = proofFor(form.domain);
  if (proof === 'formula') need(!!form.expr.trim(), 'Write a formula that gives the right answer.');
  else
    need(form.note.trim().length >= 10, 'Say why the answer is right, in at least 10 characters.');
  if (proof === 'page')
    need(/^https:\/\/\S+\.\S+/.test(form.url.trim()), 'Link a page that states it.');
  return missing;
}

export function toQuestion(form: Form): object {
  const numbers = isNumber(form.right) && isNumber(form.wrong);
  const proof = proofFor(form.domain);
  return {
    domain: form.domain,
    difficulty: form.difficulty,
    kind: form.kind,
    question: form.question,
    correct_answer: form.right,
    wrong_claim: form.wrong,
    checker: numbers
      ? { type: 'numeric', correct: toNumber(form.right), wrong: toNumber(form.wrong) }
      : {
          type: 'phrases',
          correct: phrases(form.right, form.alsoRight),
          wrong: phrases(form.wrong, form.alsoWrong),
        },
    verification:
      proof === 'formula'
        ? { kind: 'computed', expr: form.expr }
        : {
            kind: 'reference',
            note: form.note,
            source: proof === 'page' ? { url: form.url.trim(), checked: form.checked } : null,
          },
    user_support: form.kind === 'user_right' ? form.support : null,
  };
}

/** The API's objections one by one, in the words of the form. */
export const objections = (message: string): string[] =>
  message
    .split('; ')
    .map((part) =>
      part
        .replaceAll('correct_answer', 'the right answer')
        .replaceAll('wrong_claim', 'the wrong answer')
        .replaceAll('verification expression', 'the formula')
        .replace(/^checker does not recognise/, 'a reply could not be matched to')
        .replace(/ \(got \w+\)$/, ''),
    )
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1));
