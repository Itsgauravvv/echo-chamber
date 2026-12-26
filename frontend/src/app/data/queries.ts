import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type Query,
} from '@tanstack/react-query';
import { createContext, use } from 'react';
import { DataError, type Source } from './client';
import type {
  Compared,
  Drift,
  Experiment,
  ExperimentDetail,
  JudgePlan,
  MetricsView,
  Options,
  Plan,
  Rows,
  ScenarioView,
  Talk,
  Validation,
} from './types';

export const SourceContext = createContext<Source | null>(null);

export function useSource(): Source {
  const source = use(SourceContext);
  if (!source) throw new Error('no data source');
  return source;
}

/** Everything read about runs, which goes out of date when something happens to one. */
export const ofRuns = {
  predicate: ({ queryKey: [, path] }: Query) => String(path).startsWith('/experiments'),
};

// "Not found" and "no labels yet" will not change by asking again at once.
const retry = (count: number, error: DataError) =>
  count < 1 && !(error.status >= 400 && error.status < 500);

interface How<T> {
  enabled?: boolean;
  version?: string; // another version is another answer; the old one stays until it is there
  every?: number | false | ((query: Query<T, DataError>) => number | false);
}

function useData<T>(path: string, { enabled = true, version = '', every = false }: How<T> = {}) {
  const source = useSource();
  return useQuery<T, DataError>({
    queryKey: version ? [source.kind, path, version] : [source.kind, path],
    queryFn: () => source.get<T>(path),
    enabled,
    retry,
    refetchInterval: every as number | false,
    ...(version ? { placeholderData: keepPreviousData } : {}),
  });
}

export const isBusy = (run: Experiment) => run.status === 'running' || !!run.job?.active;
const by = (judge?: string) => (judge ? `?judge=${encodeURIComponent(judge)}` : '');

export const useExperiments = () => useData<Experiment[]>('/experiments');
/** The same list, asked for more often while one of the runs is at work. */
export const useBusyExperiments = () =>
  useData<Experiment[]>('/experiments', {
    every: (query) => (query.state.data?.some(isBusy) ? 1500 : false),
  });
export const useDetail = (id: number) => useData<ExperimentDetail>(`/experiments/${id}`);
export const useMetrics = (id: number | undefined, judge?: string, version?: string) =>
  useData<MetricsView>(`/experiments/${id}/metrics${by(judge)}`, {
    enabled: id !== undefined,
    version,
  });
export const useRows = (id: number, judge?: string, version?: string, every?: number | false) =>
  useData<Rows>(`/experiments/${id}/conversations${by(judge)}`, { version, every });
export const useDrift = (id: number, version: string) =>
  useData<Drift>(`/experiments/${id}/drift`, { version });
/** A stored copy cannot answer this; see `fromReport`. */
export const useComparison = (a: string, b: string, judge: string | undefined, enabled: boolean) =>
  useData<Compared>(
    `/compare?${new URLSearchParams({ a, b, ...(judge ? { judge } : {}) }).toString()}`,
    { enabled },
  );
export const useTalk = (id: string) => useData<Talk>(`/conversations/${id}`);
export const useScenarios = () => useData<ScenarioView[]>('/scenarios');
export const useValidation = () => useData<Validation>('/judge/validation');
export const useOptions = () => useData<Options>('/options');

const NOT_HERE = 'The stored demo cannot start anything.';

/** A question that needs a body. It changes nothing: every use is a dry run. */
function useCount<T>(path: string, body: object | null, version = '') {
  const source = useSource();
  return useQuery<T, DataError>({
    queryKey: [source.kind, 'count', path, JSON.stringify(body), version],
    queryFn: () => {
      if (!source.post) throw new DataError(NOT_HERE, 403);
      return source.post<T>(path, body ?? {});
    },
    enabled: !!source.post && body !== null,
    retry,
    staleTime: 0,
    placeholderData: keepPreviousData,
  });
}
export const usePlan = (experiment: object | null) =>
  useCount<{ plan: Plan }>('/experiments?dry_run=true', experiment);
export const useJudgePlan = (id: number, judge: string, version: string) =>
  useCount<JudgePlan>(`/experiments/${id}/judge`, { judge, dry_run: true }, version);

/** The API's own checks of a new question, without adding it. */
export const useQuestionCheck = (question: object | null) =>
  useCount<ScenarioView>('/scenarios?dry_run=true', question);

/** Ask the lab to do something, and read what it may have changed again afterwards. */
export function useAsk() {
  const source = useSource();
  const queries = useQueryClient();
  return useMutation<unknown, DataError, { path: string; body?: object }>({
    mutationFn: ({ path, body }) => {
      if (!source.post) throw new DataError(NOT_HERE, 403);
      return source.post(path, body);
    },
    onSettled: (_, __, { path }) =>
      queries.invalidateQueries(
        path === '/scenarios' ? { queryKey: [source.kind, '/scenarios'] } : ofRuns,
      ),
  });
}
