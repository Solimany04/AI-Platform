import { expect, test } from './fake-api';

const SCRIPT = `def run(text, llm):
    return [{"question": "Q?", "options": ["A", "B"], "correct_option_id": 0}]
`;

test.describe('scripts', () => {
  test.beforeEach(({ api }) => {
    api.loginAs();
  });

  test('uploads a new version, shows its code and switches back to the old one', async ({
    page,
  }) => {
    await page.goto('/scripts');
    await expect(page.getByRole('heading', { name: 'Scripts', exact: true })).toBeVisible();
    await expect(page.getByRole('link', { name: 'sample script' })).toHaveAttribute(
      'href',
      'https://github.com/Solimany04/AI-Platform/blob/main/examples/quiz_script.py',
    );
    await expect(page.getByRole('button', { name: 'Upload' })).toBeDisabled();

    await page.getByLabel('Script file').setInputFiles({
      name: 'quiz_v2.py',
      mimeType: 'text/x-python',
      buffer: Buffer.from(SCRIPT),
    });
    await page.getByLabel('Notes').fill('shorter explanations');
    await page.getByRole('button', { name: 'Upload' }).click();

    const v2 = page.getByRole('listitem').filter({ hasText: 'Version 2' });
    await expect(v2).toContainText('active');
    await expect(v2).toContainText('shorter explanations');
    await expect(page.getByLabel('Notes')).toHaveValue('');

    await v2.getByRole('button', { name: 'View code' }).click();
    await expect(v2.locator('pre')).toContainText('def run(text, llm):');
    await v2.getByRole('button', { name: 'Hide code' }).click();
    await expect(v2.locator('pre')).toBeHidden();

    const v1 = page.getByRole('listitem').filter({ hasText: 'Version 1' });
    await v1.getByRole('button', { name: 'Use this version' }).click();
    await expect(v1).toContainText('active');
    await expect(v2.getByRole('button', { name: 'Use this version' })).toBeVisible();
  });

  test('shows why a script was refused', async ({ page }) => {
    await page.goto('/scripts');
    await page.getByLabel('Script file').setInputFiles({
      name: 'broken.py',
      mimeType: 'text/x-python',
      buffer: Buffer.from('print("hi")'),
    });
    await page.getByRole('button', { name: 'Upload' }).click();
    await expect(page.getByText('The script needs a run(text, llm) function.')).toBeVisible();
  });

  test('says when there is no script yet', async ({ page, api }) => {
    api.scripts.length = 0;
    await page.goto('/scripts');
    await expect(page.getByText('No script yet. Upload one to submit quiz jobs.')).toBeVisible();
  });
});
