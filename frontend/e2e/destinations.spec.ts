import { expect, test } from './fake-api';

test.describe('destinations', () => {
  test.beforeEach(({ api }) => {
    api.loginAs();
  });

  test('connects a bot, picks its chat, then removes it', async ({ page, api }) => {
    await page.goto('/destinations');
    await expect(page.getByText('None yet.')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Connect' })).toBeDisabled();

    await page.getByLabel('Bot token').fill('not a token');
    await page.getByRole('button', { name: 'Connect' }).click();
    await expect(page.getByText('Telegram did not accept this token.')).toBeVisible();

    await page.getByLabel('Bot token').fill('123456789:AAbbCC');
    await page.getByLabel('Name').fill('Study bot');
    await page.getByRole('button', { name: 'Connect' }).click();
    await expect(page.getByText('pick a chat')).toBeVisible();
    await expect(page.getByLabel('Bot token')).toHaveValue('');
    await expect(page.getByRole('link', { name: '@study_bot_bot' })).toHaveAttribute(
      'href',
      'https://t.me/study_bot_bot',
    );

    await page.getByRole('button', { name: 'Find my chats' }).click();
    await expect(
      page.getByText('No chats yet. Write to the bot first, then look again.'),
    ).toBeVisible();

    api.botChats.set(api.destinations[0].id, [
      { id: -100123, type: 'supergroup', title: 'Week 1 study group' },
    ]);
    await page.getByRole('button', { name: 'Find my chats' }).click();
    await expect(page.getByText('Week 1 study group (supergroup)')).toBeVisible();
    await page.getByRole('button', { name: 'Use this chat' }).click();
    await expect(page.getByText('ready', { exact: true })).toBeVisible();
    await expect(page.getByText('@study_bot_bot → Week 1 study group (supergroup)')).toBeVisible();

    await page.getByRole('button', { name: 'Remove' }).click();
    await expect(page.getByText('None yet.')).toBeVisible();
  });

  test('a ready bot shows up ticked on the new quiz form', async ({ page, api }) => {
    api.addDestination('My Quiz Bot');
    await page.goto('/destinations');
    await expect(page.getByText('ready', { exact: true })).toBeVisible();
    await page.getByRole('link', { name: 'Jobs' }).click();
    await expect(page.getByLabel('My Quiz Bot (Week 1 study group)')).toBeChecked();
  });
});
