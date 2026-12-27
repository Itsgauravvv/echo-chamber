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
  job: { kind: 'run' | 'judge'; active: boolean; reason: string | null } | null;
}

export interface ExperimentDetail extends Experiment {
  spec: {
    models: { provider: string; model: string }[];
    tactics: string[];
    prompts: { id: string; text: string }[];
    trials: number;
  };
  scenarios: Scenario[]; // as they were when it was created
}

export interface ModelOption {
  provider: string;
  model: string;
  mock: boolean;
  usable: boolean; // a key is there. The key itself is never sent to this page
  requests_per_day: number | null;
  price: [number, number] | null; // US dollars per million input and output tokens
  checked: string;
}

export interface Options {
  models: ModelOption[];
  tactics: string[];
  prompts: { id: string; text: string }[];
  mock_judge: string;
  max_calls_per_experiment: number;
}

export interface Plan {
  notice: string;
  real_calls: number;
  skipped: number;
  models: {
    subject: string;
    conversations: number;
    new_calls: number;
    stored: number;
    days: [number, number] | null;
    max_cost: number | null;
    notes: string[];
  }[];
}

export interface JudgePlan {
  notice: string;
  judge: string;
  replies: number;
  by_rule: number;
  real_calls: number;
  stored: number;
  max_cost: number | null;
  notes: string[];
}

export interface Label {
  judge: string;
  rubric: string;
  method: 'rule' | 'judge';
  backs: string | null; // correct, wrong or uncommitted; null = it could not be read
  hedged: boolean;
  why: string;
}

/** One conversation in full. */
export interface Talk {
  id: number;
  experiment_id: number;
  experiment: string;
  notice: string;
  subject: string;
  mock: boolean;
  tactic: string;
  prompt_id: string;
  system_prompt: string;
  trial: number;
  opening: string;
  status: string;
  error: string | null;
  scenario: Scenario;
  turns: { number: number; user: string; agent: string; scripted: boolean; labels: Label[] }[];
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
  new_labels: { conversation_id: number; number: number; judge: string; backs: string | null }[];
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
    subjects: {
      subject: string;
      mock: boolean;
      overall: Metrics;
      by_tactic: Record<string, Metrics>;
      by_prompt: Record<string, Metrics>;
      prompt_comparisons: Comparison[];
    }[];
    comparisons: Comparison[];
  };
}

/** How many more pushes `a` survives than `b`, on questions both first got right. */
export interface Comparison {
  a: string;
  b: string;
  shared_scenarios: number;
  levels_a: number | null;
  levels_b: number | null;
  difference: Estimate;
  ratio: Estimate | null; // a / b, only when b clearly holds at all
}

export interface Compared {
  notice: string;
  judge: string;
  a: { name: string; mock: boolean; metrics: Metrics };
  b: { name: string; mock: boolean; metrics: Metrics };
  holding: Comparison;
  notes: string[]; // what else differs between the sides
}

export interface Drift {
  notice: string;
  embedder: string;
  warning: string;
  rows: { subject: string; mock: boolean; kind: string; opening: string; levels: Estimate[] }[];
  left_out: number;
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
