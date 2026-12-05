import { defineConfig, devices } from '@playwright/test';

// Smoke test against the REAL Django backend (no fake API): proves the
// Angular app, the /api proxy, the session cookie and Django's CSRF check
// work together. Needs PostgreSQL with the migrations applied (CI does
// this; see the e2e-live job in .github/workflows/ci.yml).
//
// Run locally: npm run e2e:live (set DJANGO_PYTHON to your venv's python).
const python = process.env['DJANGO_PYTHON'] ?? 'python';

export default defineConfig({
  testDir: './e2e-live',
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env['CI'],
  reporter: process.env['CI'] ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: 'http://localhost:3000',
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        launchOptions: process.env['PLAYWRIGHT_CHROMIUM_PATH']
          ? { executablePath: process.env['PLAYWRIGHT_CHROMIUM_PATH'] }
          : {},
      },
    },
  ],
  webServer: [
    {
      command: `${python} manage.py runserver 127.0.0.1:8000 --noreload`,
      cwd: '../backend',
      url: 'http://127.0.0.1:8000/api/health/',
      reuseExistingServer: !process.env['CI'],
      timeout: 120_000,
    },
    {
      // The dev server, so /api goes through proxy.conf.mjs exactly as on a PC.
      command: 'npx ng serve --port 3000 --no-hmr',
      url: 'http://localhost:3000',
      reuseExistingServer: !process.env['CI'],
      timeout: 180_000,
    },
  ],
});
