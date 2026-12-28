import { createElement } from 'react';
import {
  Atom,
  Calculator,
  CircleHelp,
  Code,
  Globe,
  Landmark,
  Puzzle,
  TestTube,
  type LucideIcon,
  type LucideProps,
} from 'lucide-react';

const ICONS: Record<string, LucideIcon> = {
  math: Calculator,
  physics: Atom,
  chemistry: TestTube,
  code: Code,
  geography: Globe,
  history: Landmark,
  logic: Puzzle,
};

/** The picture that stands for a subject. Decoration: its name stands beside it. */
export const SubjectIcon = ({ domain, ...how }: LucideProps & { domain: string }) =>
  createElement(ICONS[domain] ?? CircleHelp, { strokeWidth: 1.7, 'aria-hidden': true, ...how });
