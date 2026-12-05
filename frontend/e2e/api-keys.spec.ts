import { expect, test } from './fake-api';

test.describe('API keys', () => {
  test('creates a key, shows it once, copies it and revokes it', async ({ page, api, context }) => {
    await context.grantPermissions(['clipboard-read', 'clipboard-write']);
    api.loginAs();
    await page.goto('/api-keys');
    await expect(page.getByText('No keys yet.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'API docs' })).toHaveAttribute(
      'href',
      '/api/v1/docs/',
    );

    await expect(page.getByRole('button', { name: 'Create key' })).toBeDisabled();
    await page.getByLabel('Key name').fill('my study app');
    await page.getByRole('button', { name: 'Create key' }).click();

    await expect(page.getByText('Copy your key now')).toBeVisible();
    const secret = (await page.locator('app-new-key-box code').textContent())!.trim();
    expect(secret).toMatch(/^aip_/);
    await page.getByRole('button', { name: 'Copy', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Copied' })).toBeVisible();
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(secret);

    await page.getByRole('button', { name: 'I saved it' }).click();
    await expect(page.getByText('Copy your key now')).toBeHidden();
    await expect(page.getByText(secret)).toBeHidden();

    const row = page.getByRole('listitem').filter({ hasText: 'my study app' });
    await expect(row).toContainText('never used');
    await row.getByRole('button', { name: 'Revoke' }).click();
    await expect(row).toContainText('revoked');
    await expect(row.getByRole('button', { name: 'Revoke' })).toBeHidden();
  });

  test('the demo account can look but not create or revoke', async ({ page, api }) => {
    api.apiKeys.push({
      id: 'k-demo',
      name: 'demo key',
      prefix: 'aip_demo1234',
      created_at: '2026-12-02T06:35:18Z',
      last_used_at: null,
      revoked_at: null,
    });
    api.loginAs('demo@example.com');
    await page.goto('/api-keys');
    await expect(page.getByText('demo key')).toBeVisible();
    await expect(page.getByLabel('Key name')).toBeHidden();
    await expect(page.getByRole('button', { name: 'Revoke' })).toBeHidden();
  });
});
