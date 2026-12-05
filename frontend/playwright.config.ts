import { defineConfig, devices } from '@playwright/test';

// End-to-end tests: a real browser drives the Angular app. Django is not
// needed: e2e/fake-api.ts answers every /api call inside the browser, the
// way the real REST API does. Run with `npm run e2e`.
const PORT = 4300;

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env['CI'],
  retries: process.env['CI'] ? 1 : 0,
  reporter: process.env['CI'] ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        // Lets a machine with its own Chromium skip `npx playwright install`.
        launchOptions: process.env['PLAYWRIGHT_CHROMIUM_PATH']
          ? { executablePath: process.env['PLAYWRIGHT_CHROMIUM_PATH'] }
          : {},
      },
    },
  ],
  webServer: {
    command: `npx ng serve --port ${PORT} --no-hmr`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env['CI'],
    timeout: 180_000,
  },
});
