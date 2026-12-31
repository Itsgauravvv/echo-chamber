import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { HashRouter } from 'react-router';
import { initPrefs } from '../shared/prefs';
import { countVisits } from '../shared/visits';
import { App } from './App';
import './app.css';
import { connect } from './data/client';

initPrefs();
countVisits('by hand');
const queries = new QueryClient({ defaultOptions: { queries: { staleTime: 15_000 } } });
const root = document.getElementById('root');
if (!root) throw new Error('no #root');
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      {/* Addresses after "#" need nothing from the host, so any static host will do. */}
      <HashRouter>
        <App connect={() => connect(location)} />
      </HashRouter>
    </QueryClientProvider>
  </StrictMode>,
);
