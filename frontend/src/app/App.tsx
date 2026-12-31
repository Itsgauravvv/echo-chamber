import { useQuery } from '@tanstack/react-query';
import { useEffect } from 'react';
import { Route, Routes, useLocation } from 'react-router';
import { visited } from '../shared/visits';
import { Shell } from './components/Shell';
import { Failure, Loading } from './components/states';
import type { Source } from './data/client';
import { SourceContext } from './data/queries';
import { AddQuestion } from './pages/AddQuestion';
import { Compare } from './pages/Compare';
import { Home } from './pages/Home';
import { JudgeCheck } from './pages/JudgeCheck';
import { Lab } from './pages/Lab';
import { Method } from './pages/Method';
import { Missing } from './pages/Missing';
import { Questions } from './pages/Questions';
import { Run } from './pages/Run';
import { Runs } from './pages/Runs';
import { Talk } from './pages/Talk';

export function App({ connect }: { connect: () => Promise<Source> }) {
  const { pathname } = useLocation();
  useEffect(() => visited(pathname), [pathname]);
  const source = useQuery({
    queryKey: ['source'],
    queryFn: connect,
    staleTime: Infinity,
    retry: 1,
  });
  if (source.isPending) return <Loading what="the lab" full />;
  if (source.isError) return <Failure error={source.error} retry={() => source.refetch()} full />;
  return (
    <SourceContext value={source.data}>
      <Shell>
        <Routes>
          <Route index element={<Home />} />
          <Route path="lab" element={<Lab />} />
          <Route path="runs" element={<Runs />} />
          <Route path="runs/:id" element={<Run />} />
          <Route path="conversations/:id" element={<Talk />} />
          <Route path="compare" element={<Compare />} />
          <Route path="questions/new" element={<AddQuestion />} />
          <Route path="questions/:id?" element={<Questions />} />
          <Route path="method" element={<Method />} />
          <Route path="judge" element={<JudgeCheck />} />
          <Route path="*" element={<Missing />} />
        </Routes>
      </Shell>
    </SourceContext>
  );
}
