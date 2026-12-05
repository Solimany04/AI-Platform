import { expect, test } from './fake-api';

test.describe('dashboard', () => {
  test.beforeEach(({ api }) => {
    api.loginAs();
  });

  test('shows who is signed in and that there are no workers yet', async ({ page }) => {
    await page.goto('/dashboard');
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
    await expect(page.getByText('Signed in as sara@example.com.')).toBeVisible();
    await expect(page.getByText('No workers yet. Add one to run jobs on your PC.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Dashboard' })).toHaveClass(/font-semibold/);
  });

  test('pairs a new PC: the code shows until the PC appears', async ({ page, api }) => {
    await page.goto('/dashboard');
    await page.getByRole('button', { name: 'Add a worker' }).click();
    await expect(page.getByText('aiplatform-worker pair CODE-0001')).toBeVisible();
    await expect(page.getByText('Waiting for your PC...')).toBeVisible();

    api.pairWorker('Home PC');
    // The panel checks every 3 seconds while a code is on screen.
    await expect(page.getByText('Home PC')).toBeVisible({ timeout: 8000 });
    await expect(page.getByText('Waiting for your PC...')).toBeHidden();
    await expect(page.getByText('windows, version 0.3.0')).toBeVisible();
    await expect(page.getByText('Model: Qwen2.5 3B Instruct (llama.cpp)')).toBeVisible();
    await expect(page.getByText('online', { exact: true })).toBeVisible();
  });

  test('revokes a PC', async ({ page, api }) => {
    api.pairWorker('Old laptop');
    await page.goto('/dashboard');
    await page.getByRole('button', { name: 'Revoke' }).click();
    await expect(page.getByText('revoked', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Revoke' })).toBeHidden();
  });

  test('picks up status changes on its own', async ({ page, api }) => {
    const worker = api.pairWorker('Desk PC');
    await page.goto('/dashboard');
    await expect(page.getByText('online', { exact: true })).toBeVisible();
    worker.status = 'offline';
    // Refreshed every 5 seconds.
    await expect(page.getByText('offline', { exact: true })).toBeVisible({ timeout: 8000 });
  });
});
