import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig } from '@playwright/test'

const API_PORT = 8123
const WEB_PORT = 5199

export default defineConfig({
  testDir: 'e2e',
  forbidOnly: true,
  reporter: 'list',
  use: { baseURL: `http://127.0.0.1:${WEB_PORT}`, locale: 'en-US' },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1440, height: 900 } } },
    { name: 'mobile', use: { viewport: { width: 390, height: 844 } } },
  ],
  webServer: [
    {
      command: `uv run uvicorn api.main:app --port ${API_PORT}`,
      cwd: '..',
      url: `http://127.0.0.1:${API_PORT}/api/levels`,
      env: { TRACEFLOOR_DATA_DIR: mkdtempSync(join(tmpdir(), 'tracefloor-e2e-')) },
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      env: { TRACEFLOOR_API: `http://127.0.0.1:${API_PORT}` },
    },
  ],
})
