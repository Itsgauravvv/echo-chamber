import { defineConfig } from '@playwright/test';

// Ports of its own, so that a lab in use on 8000 and 5173 is never touched.
const API = 8020;
const SITE = 5183;
const site = `http://localhost:${SITE}`;
const out = 'node_modules/.e2e';

export default defineConfig({
  testDir: 'e2e',
  outputDir: 'node_modules/.e2e-results',
  timeout: 90_000,
  expect: { timeout: 20_000 }, // a cold machine without a graphics card is slow, not wrong
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  forbidOnly: !!process.env.CI,
  use: { baseURL: site, channel: 'chrome', trace: 'retain-on-failure' }, // the installed Chrome
  webServer: [
    {
      command: `uv run python ../frontend/e2e/api.py ${API} ${site}`,
      cwd: '../backend',
      url: `http://127.0.0.1:${API}/health`,
      reuseExistingServer: false,
    },
    {
      command: `npx vite build --outDir ${out} --emptyOutDir && npx vite preview --outDir ${out} --port ${SITE} --strictPort`,
      url: site,
      env: { VITE_API: `http://127.0.0.1:${API}` },
      reuseExistingServer: false,
    },
  ],
});
