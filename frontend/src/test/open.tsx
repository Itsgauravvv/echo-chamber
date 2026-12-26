import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { readFileSync } from 'node:fs';
import { MemoryRouter, useLocation } from 'react-router';
import { App } from '../app/App';
import type { Source } from '../app/data/client';
import type { Health } from '../app/data/types';

// The pages are tested on the snapshot that is published with the site.
export const stored = (path: string): unknown =>
  JSON.parse(readFileSync(`public/snapshot${path.split('?')[0]}.json`, 'utf8'));

export type Change = (path: string) => unknown;
export function open(
  address: string,
  change: Change = () => undefined,
  more: Partial<Source> = {},
) {
  const source: Source = {
    kind: 'snapshot',
    ...more,
    health: stored('/health') as Health,
    get: async <T,>(path: string) => (change(path) ?? stored(path)) as T,
  };
  const Address = () => {
    const { pathname, search } = useLocation();
    return <output data-testid="address">{pathname + search}</output>;
  };
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[address]}>
        <App connect={async () => source} />
        <Address />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}
export const address = () => screen.getByTestId('address').textContent;
