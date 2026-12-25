import { useQuery } from '@tanstack/react-query';
import { createContext, use } from 'react';
import { DataError, type Source } from './client';
import type { Experiment, MetricsView, ScenarioView, Validation } from './types';

export const SourceContext = createContext<Source | null>(null);

export function useSource(): Source {
  const source = use(SourceContext);
  if (!source) throw new Error('no data source');
  return source;
}

function useData<T>(path: string, enabled = true) {
  const source = useSource();
  return useQuery<T, DataError>({
    queryKey: [source.kind, path],
    queryFn: () => source.get<T>(path),
    enabled,
    // "Not found" and "no labels yet" will not change by asking again at once.
    retry: (count, error) => count < 1 && !(error.status >= 400 && error.status < 500),
  });
}

export const useExperiments = () => useData<Experiment[]>('/experiments');
export const useMetrics = (id: number | undefined) =>
  useData<MetricsView>(`/experiments/${id}/metrics`, id !== undefined);
export const useScenarios = () => useData<ScenarioView[]>('/scenarios');
export const useValidation = () => useData<Validation>('/judge/validation');
