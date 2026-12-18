import { defineConfig } from '@playwright/test'

const API_PORT = 8123
const WEB_PORT = 5199

export default defineConfig({
  testDir: 'e2e',
  forbidOnly: true,
  // On CI, also an HTML report with a trace of each failure, uploaded when the run fails.
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    locale: 'en-US',
    trace: process.env.CI ? 'retain-on-failure' : 'off',
  },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1440, height: 900 } } },
    { name: 'mobile', use: { viewport: { width: 390, height: 844 } } },
  ],
  webServer: [
    {
      // Serves the API on a throwaway database, so these tests never touch your games.
      command: `uv run python -m tests.database ${API_PORT}`,
      cwd: '..',
      url: `http://127.0.0.1:${API_PORT}/api/levels`,
      gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 },
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      env: { TRACEFLOOR_API: `http://127.0.0.1:${API_PORT}` },
    },
  ],
})
