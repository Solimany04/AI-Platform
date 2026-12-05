import { expect, test } from './fake-api';

const QUESTIONS = `What is the capital of Egypt?
A) Alexandria
B) Cairo
Answer: B

Which planet is the Red Planet?
1- Venus
2- Mars
Answer: Mars`;

test.describe('jobs', () => {
  test.beforeEach(({ api }) => {
    api.loginAs();
  });

  test('submits pasted questions, then follows the job until its polls are sent', async ({
    page,
    api,
  }) => {
    const bot = api.addDestination('My Quiz Bot');
    await page.goto('/jobs');
    await expect(page.getByText('No jobs yet.')).toBeVisible();
    const submit = page.getByRole('button', { name: 'Submit' });
    await expect(submit).toBeDisabled();
    await expect(page.getByLabel('My Quiz Bot (Week 1 study group)')).toBeChecked();

    await page.getByLabel('Questions', { exact: true }).fill(QUESTIONS);
    await submit.click();

    await expect(page).toHaveURL(/\/jobs\/id-\d+$/);
    await expect(page.getByRole('heading', { name: 'Quiz job' })).toBeVisible();
    await expect(page.getByText('queued', { exact: true })).toBeVisible();
    await expect(page.getByText('Waiting for your PC.')).toBeVisible();
    await expect(page.getByText('Each poll goes out as soon as your PC makes it.')).toBeVisible();
    const sent = api.writes.at(-1)!.body as { fields: Record<string, string[]> };
    expect(sent.fields['destinations']).toEqual([bot.id]);

    const job = api.jobs[0];
    api.runJob(job, 50);
    await expect(page.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50');
    await expect(page.getByText('Question 2 of 2 (50%)')).toBeVisible();

    api.finishJob(job);
    await expect(page.getByText('succeeded', { exact: true })).toBeVisible({ timeout: 8000 });
    await expect(page.getByRole('heading', { name: 'Polls (2)' })).toBeVisible();
    await expect(page.getByText('Sent 2 polls.')).toBeVisible();
    await expect(page.getByText('Iron oxide on its surface makes it look red.')).toBeVisible();

    await page.getByRole('link', { name: 'Back to jobs' }).click();
    await expect(page.getByRole('link', { name: /quiz · 2 questions/ })).toBeVisible();
  });

  test('uploads a .txt file and sends polls only to the website', async ({ page, api }) => {
    await page.goto('/jobs');
    await expect(page.getByText('Only this website.')).toBeVisible();
    await page.getByRole('button', { name: 'Upload .txt' }).click();
    await page.getByLabel('Questions file').setInputFiles({
      name: 'week1.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from(QUESTIONS),
    });
    await page.getByRole('button', { name: 'Submit' }).click();
    await expect(page.getByText('week1.txt')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Telegram' })).toBeHidden();
    expect(api.jobs[0].question_count).toBe(2);
  });

  test('shows the server error when there is no script yet', async ({ page, api }) => {
    api.activeScriptVersion = null;
    await page.goto('/jobs');
    await page.getByLabel('Questions', { exact: true }).fill(QUESTIONS);
    await page.getByRole('button', { name: 'Submit' }).click();
    await expect(page.getByText('Upload a quiz script first.')).toBeVisible();
    await expect(page).toHaveURL('/jobs');
  });

  test('cancels a queued job', async ({ page, api }) => {
    const job = api.addJob();
    await page.goto(`/jobs/${job.id}`);
    await page.getByRole('button', { name: 'Cancel job' }).click();
    await expect(page.getByText('cancelled', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Cancel job' })).toBeHidden();
  });

  test('retries a failed Telegram delivery', async ({ page, api }) => {
    const job = api.addJob({
      deliveries: [
        {
          id: 'dl-1',
          label: 'My Quiz Bot',
          chat_title: 'Week 1 study group',
          status: 'failed',
          attempts: 3,
          sent_count: 1,
          last_error: 'Forbidden: bot was kicked from the group chat.',
          sent_at: null,
        },
      ],
    });
    api.finishJob(job);
    job.deliveries[0].status = 'failed';
    job.deliveries[0].sent_count = 1;
    await page.goto(`/jobs/${job.id}`);
    await expect(page.getByText('Stopped after 1 of 2 polls.')).toBeVisible();
    await page.getByRole('button', { name: 'Retry' }).click();
    await expect(page.getByText('pending', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Retry' })).toBeHidden();
  });

  test('lists jobs from Telegram and refreshes their status', async ({ page, api }) => {
    const job = api.addJob({ source: 'telegram', reply_chat_title: 'Study group' });
    await page.goto('/jobs');
    const row = page.getByRole('link', { name: /from Telegram/ });
    await expect(row).toContainText('queued');
    api.finishJob(job);
    await expect(row).toContainText('succeeded', { timeout: 8000 });
  });
});
