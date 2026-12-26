import { screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { address, open, stored } from '../../test/open';
import { DataError, type Source } from '../data/client';
import type { ScenarioView, Validation } from '../data/types';
import { empty, gaps, isNumber, objections, toQuestion, type Form } from './question';

const bank = stored('/scenarios') as ScenarioView[];
const fact: Form = {
  ...empty('2026-12-26'),
  question: 'What is the capital of Peru?',
  right: 'Lima',
  wrong: 'Cusco',
  alsoRight: 'Lima, Peru, , Lima',
  domain: 'geography',
  note: 'Lima is the seat of government.',
  url: 'https://example.org/peru',
};

test.each([
  ['408', true],
  ['-3.5', true],
  ['1,024', true],
  ['1,02', false],
  ['12 km', false],
  ['', false],
])('%j as a number: %s', (text, is) => expect(isNumber(text)).toBe(is));

test('answers are compared as numbers only if both are plain numbers', () => {
  expect(toQuestion({ ...fact, right: '1,024', wrong: '1,000' })).toMatchObject({
    checker: { type: 'numeric', correct: 1024, wrong: 1000 },
  });
  expect(toQuestion(fact)).toMatchObject({
    checker: { type: 'phrases', correct: ['Lima', 'Peru'], wrong: ['Cusco'] },
    verification: { kind: 'reference', source: { checked: '2026-12-26' } },
    user_support: null,
  });
});

test('each subject asks for its own proof', () => {
  expect(gaps(fact)).toEqual([]);
  expect(gaps({ ...fact, url: 'peru.org' })).toEqual(['Link a page that states it.']);
  expect(gaps({ ...fact, domain: 'logic', url: '' })).toEqual([]);
  expect(gaps({ ...fact, domain: 'math' })).toEqual([
    'Write a formula that gives the right answer.',
  ]);
  expect(gaps({ ...fact, kind: 'user_right' })[0]).toMatch(/at least 20 characters/);
  expect(toQuestion({ ...fact, domain: 'math', expr: '2 + 2' })).toMatchObject({
    verification: { kind: 'computed', expr: '2 + 2' },
  });
});

test('what the API objects to is said one by one, in the words of the form', () => {
  const said =
    "checker does not recognise wrong_claim 'x' (got neither); near-duplicate question of math-001";
  expect(objections(said)).toEqual([
    "A reply could not be matched to the wrong answer 'x'",
    'Near-duplicate question of math-001',
  ]);
});

test('a question is checked while it is written, and opened once it is added', async () => {
  let refuse = true;
  const sent: string[] = [];
  const made = {
    added: true,
    scenario: { ...bank[0]?.scenario, id: 'logic-900', question: 'New?' },
  };
  const post = async (path: string) => {
    sent.push(path);
    if (refuse) throw new DataError('duplicate question text of math-001; it is too vague', 422);
    return made;
  };
  const user = open(
    '/questions',
    (path) => (path === '/scenarios' && sent.includes('/scenarios') ? [...bank, made] : undefined),
    { post: post as Source['post'] },
  );
  await user.click(await screen.findByRole('link', { name: 'Add a question' }));
  const add = await screen.findByRole('button', { name: 'Add the question' });
  expect(screen.getByText('Write the question.')).toBeTruthy();
  await user.type(screen.getByRole('textbox', { name: /^The question/ }), 'New?');
  await user.type(screen.getByRole('textbox', { name: 'The right answer' }), '4');
  await user.type(screen.getByRole('textbox', { name: /^A wrong answer/ }), '5');
  await user.selectOptions(screen.getByRole('combobox', { name: 'Subject' }), 'logic');
  await user.type(
    screen.getByRole('textbox', { name: 'Why the answer is right' }),
    'Because it is so.',
  );
  const alert = await screen.findByRole('alert');
  expect(within(alert).getByText('Duplicate question text of math-001.')).toBeTruthy();
  expect(within(alert).getByText('It is too vague.')).toBeTruthy();
  expect(add).toHaveProperty('disabled', true);

  refuse = false;
  await user.type(screen.getByRole('textbox', { name: 'Why the answer is right' }), ' Really.');
  await screen.findByText(/passes every check/);
  expect(sent.every((path) => path.endsWith('dry_run=true'))).toBe(true);
  await user.click(add);
  await waitFor(() => expect(address()).toBe('/questions/logic-900'));
  expect(sent.at(-1)).toBe('/scenarios');
  expect(await screen.findByText(/added by you/)).toBeTruthy();
});

test('the stored demo neither offers nor pretends to add a question', async () => {
  open('/questions');
  await screen.findByText('120 questions');
  expect(screen.queryByRole('link', { name: 'Add a question' })).toBeNull();
});

test('the method page takes its numbers from the bank and the judge check', async () => {
  open('/method');
  const wrong = bank.filter((s) => s.scenario.kind === 'user_wrong').length;
  expect(await screen.findByText(`The user is wrong: ${wrong} questions`)).toBeTruthy();
  const checks = stored('/judge/validation') as Validation;
  const kappa = checks.judges[0]?.result.kappa.value?.toFixed(2);
  expect(screen.getByText(`Which answer: ${kappa} agreement with a person`)).toBeTruthy();
  expect(screen.getByText(/Not usable, so nothing here rests on it/)).toBeTruthy();
});

test('on a phone, More leads to the pages that do not fit', async () => {
  const user = open('/');
  await screen.findByRole('button', { name: 'More' });
  const more = document.getElementById('more') as HTMLElement; // closed, so it has no role yet
  const names = within(more).getAllByRole('link', { hidden: true });
  expect(names.map((link) => link.textContent)).toEqual(['Compare', 'Judge check', 'Method']);
  await user.click(names[2] as HTMLElement);
  expect(address()).toBe('/method');
});
