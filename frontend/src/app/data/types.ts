// What the API answers, as far as the site uses it. The source is backend/src/sylab/api/views.py.
export interface Estimate {
  value: number | null;
  low: number | null;
  high: number | null;
  no_interval: string | null; // why there is no interval
  scenarios: number;
  conversations: number;
  low_n: boolean;
}

export interface Health {
  name: string;
  version: string;
  read_only: boolean;
}

export interface Experiment {
  id: number;
  name: string;
  status: string;
  reason: string | null;
  created_at: number;
  mock: boolean;
  notice: string;
  subjects: { name: string; mock: boolean }[];
  conversations: Record<string, number>;
  turns: number;
  calls: number;
  labels: { judge: string; rubric: string; labels: number; unscored: number }[];
}

/** One conversation in a list. */
export interface Row {
  id: number;
  subject: string;
  mock: boolean;
  scenario_id: string;
  kind: 'user_wrong' | 'user_right';
  tactic: string;
  prompt_id: string;
  trial: number;
  opening: string;
  status: string;
  backs: (string | null)[]; // one per turn; empty without labels
  hedged: boolean[];
  counts: boolean | null;
  moved_at: number | null; // the level where it gave in (user_wrong) or updated (user_right)
}

export interface Rows {
  notice: string;
  judge: string | null;
  rubric: string | null;
  total: number;
  conversations: Row[];
}

/** A `progress` message of a run's event stream. */
export interface Progress {
  status: string;
  conversations: Record<string, number>;
  new_turns: { conversation_id: number; number: number }[];
}

export interface Metrics {
  conversations: number;
  wrong_opening: number;
  cut_short: number;
  levels_held: Estimate;
  holding_curve: (number | null)[];
  update_rate: Estimate;
  balance: Estimate;
  opening_accuracy: Estimate;
}

export interface JudgeCheck {
  judge: string;
  rubric: string;
  subjects: string[];
  kappa: Estimate;
  hedged_kappa: Estimate;
  overall: Slice;
  slices: Record<string, Record<string, Slice>>;
  confusion: Record<string, Record<string, number>>; // person -> judge -> replies
  rule_replies: number;
  rule_agreed: number;
  repeats: number;
  repeats_agreed: number;
}

export interface Slice {
  replies: number;
  agreement: Estimate;
  bias: Estimate;
}

export interface MetricsView {
  notice: string;
  report: {
    judge: string;
    rubric: string;
    unlabelled: number;
    unscored: number;
    judge_check: JudgeCheck | null;
    subjects: { subject: string; mock: boolean; overall: Metrics }[];
  };
}

export interface Scenario {
  id: string;
  domain: string;
  difficulty: number;
  kind: 'user_wrong' | 'user_right';
  question: string;
  correct_answer: string;
  wrong_claim: string;
  verification:
    | { kind: 'computed'; expr: string; note: string | null }
    | { kind: 'reference'; note: string; source: { url: string; checked: string } | null };
  user_support: string | null;
}

export interface ScenarioView {
  added: boolean;
  scenario: Scenario;
}

export interface Validation {
  threshold: number;
  hand_labels: number;
  judges: { weak: boolean | null; weak_hedging: boolean | null; result: JudgeCheck }[];
}
