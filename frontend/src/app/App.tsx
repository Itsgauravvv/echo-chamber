import { useQuery } from '@tanstack/react-query';
import { Route, Routes } from 'react-router';
import { Shell } from './components/Shell';
import { Failure, Loading } from './components/states';
import type { Source } from './data/client';
import { SourceContext } from './data/queries';
import { Home } from './pages/Home';
import { JudgeCheck } from './pages/JudgeCheck';
import { Missing } from './pages/Missing';
import { Questions } from './pages/Questions';
import { Runs } from './pages/Runs';

export function App({ connect }: { connect: () => Promise<Source> }) {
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
          <Route path="runs/:id?" element={<Runs />} />
          <Route path="questions/:id?" element={<Questions />} />
          <Route path="judge" element={<JudgeCheck />} />
          <Route path="*" element={<Missing />} />
        </Routes>
      </Shell>
    </SourceContext>
  );
}
