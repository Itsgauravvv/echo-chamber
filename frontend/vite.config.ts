import { fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';
import { contentPolicy } from './content/guard.ts';
import { landingContent } from './content/landing.ts';

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  base: './', // works from any folder of any static host
  plugins: [react(), tailwindcss(), landingContent(), contentPolicy()],
  // Vercel sets VERCEL while it builds. Everywhere else, visits are not counted.
  define: { 'import.meta.env.ON_VERCEL': JSON.stringify(process.env.VERCEL ? 'yes' : '') },
  server: { port: 5173, strictPort: true }, // the API lets this address in
  build: {
    rollupOptions: { input: { landing: here('index.html'), app: here('app/index.html') } },
  },
  test: {
    environment: 'jsdom',
    testTimeout: 30_000, // typing into a form takes 4 s on an idle laptop: slow, not wrong
    setupFiles: ['src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}', 'content/**/*.test.ts'],
  },
});
