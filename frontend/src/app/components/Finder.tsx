import { Search } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { useExperiments, useScenarios } from '../data/queries';
import { questionEntry, runEntry, type Entry } from './find';
import { SearchBox } from './SearchBox';

const PLACES: Entry[] = [
  { to: '/lab', title: 'Lab', note: 'page', words: 'lab new run start set up experiment' },
  { to: '/runs', title: 'Runs', note: 'page', words: 'runs experiments results' },
  { to: '/compare', title: 'Compare', note: 'page', words: 'compare two models prompts runs' },
  { to: '/questions', title: 'Questions', note: 'page', words: 'questions scenarios bank' },
  {
    to: '/method',
    title: 'Method',
    note: 'page',
    words: 'method how it works limits measures statistics',
  },
  { to: '/judge', title: 'Judge check', note: 'page', words: 'judge check kappa validation' },
];

export function Finder({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const entries = [
    ...PLACES,
    ...(useExperiments().data ?? []).map(runEntry),
    ...(useScenarios().data ?? []).map(questionEntry),
  ];
  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-label="Search everything"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
      className="finder mx-auto mt-[12vh] mb-0 w-[min(40rem,calc(100vw-2rem))] rounded-3xl border bg-surface p-0 text-ink shadow-3"
    >
      <SearchBox
        autoFocus
        label="Search pages, runs and questions"
        entries={entries}
        placeholder="Pages, runs and questions"
        before={<Search size={18} aria-hidden="true" className="flex-none text-ink-3" />}
        boxClass="flex items-center gap-3 border-b px-5 py-2"
        onDone={() => dialog.current?.close()}
      />
    </dialog>
  );
}
