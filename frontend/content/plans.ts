// What may come next. The front page, the dashboard and the README tell the same list, and a test
// compares them. Take a plan out once it works, and never write one as if it did already.
export const PLANS = [
  {
    name: 'Your own key, in your browser',
    text: 'Pick a model, paste your key and start a run right on the website. The key is to stay in your browser and go only to the company whose model you test, never to us.',
  },
  {
    name: 'You do the pushing',
    text: 'Argue with a model in your own words, and watch the string while you do.',
  },
  {
    name: 'More models, side by side',
    text: 'Claude, Gemini and open models next to the two measured so far.',
  },
  {
    name: 'The same test, again and again',
    text: 'Companies change their models. Repeating a run shows whether one has become firmer or softer.',
  },
  {
    name: 'Results to pass on',
    text: 'A link to your own run that others can read and question, and a way to suggest questions for everyone.',
  },
  {
    name: 'Harder ground',
    text: 'Longer conversations, other languages, and advice where no single answer is right.',
  },
  {
    name: 'More people behind the judge',
    text: 'Several people reading the same replies, so that the judge is not checked against one person alone.',
  },
] as const;
