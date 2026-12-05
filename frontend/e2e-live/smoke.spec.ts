import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { expect, test } from '@playwright/test';

// One user's whole first visit against the real Django API, in order.
test.describe.configure({ mode: 'serial' });

const email = `e2e-${Date.now()}@example.com`;
const password = 'a-long-test-password-42';
const sampleScript = readFileSync(join(__dirname, '..', '..', 'examples', 'quiz_script.py'));

const QUESTIONS = `What is the capital of Egypt?
A) Alexandria
B) Cairo
Answer: B`;

test('a new user signs up, sets up and queues a quiz job', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText('API is up')).toBeVisible();

  // Sign up: the first POST has to fetch Django's CSRF cookie first.
  await page.getByRole('link', { name: 'Sign up' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign up' }).click();
  await expect(page).toHaveURL('/dashboard');
  await expect(page.getByText(`Signed in as ${email}.`)).toBeVisible();
  await expect(page.getByText('No workers yet.')).toBeVisible();

  await page.getByRole('button', { name: 'Add a worker' }).click();
  await expect(page.getByText(/aiplatform-worker pair [A-Z0-9]{4}-[A-Z0-9]{4}/)).toBeVisible();

  // Upload the sample script from the repo.
  await page.getByRole('link', { name: 'Scripts' }).click();
  await page.getByLabel('Script file').setInputFiles({
    name: 'quiz_script.py',
    mimeType: 'text/x-python',
    buffer: sampleScript,
  });
  await page.getByLabel('Notes').fill('from the e2e test');
  await page.getByRole('button', { name: 'Upload' }).click();
  const version = page.getByRole('listitem').filter({ hasText: 'Version 1' });
  await expect(version).toContainText('active');
  await version.getByRole('button', { name: 'View code' }).click();
  await expect(version.locator('pre')).toContainText('def run(');

  // Queue a quiz job. No PC is paired, so it waits.
  await page.getByRole('link', { name: 'Jobs' }).click();
  await expect(page.getByText('Only this website.')).toBeVisible();
  await page.getByLabel('Questions', { exact: true }).fill(QUESTIONS);
  await page.getByRole('button', { name: 'Submit' }).click();
  await expect(page).toHaveURL(/\/jobs\/[0-9a-f-]+$/);
  await expect(page.getByText('queued', { exact: true })).toBeVisible();
  await expect(page.getByText('Not picked up yet')).toBeVisible();

  await page.getByRole('button', { name: 'Cancel job' }).click();
  await expect(page.getByText('cancelled', { exact: true })).toBeVisible();

  // API key: shown once, then revoked.
  await page.getByRole('link', { name: 'API keys' }).click();
  await page.getByLabel('Key name').fill('e2e key');
  await page.getByRole('button', { name: 'Create key' }).click();
  await expect(page.getByText('Copy your key now')).toBeVisible();
  await page.getByRole('button', { name: 'I saved it' }).click();
  const key = page.getByRole('listitem').filter({ hasText: 'e2e key' });
  await key.getByRole('button', { name: 'Revoke' }).click();
  await expect(key).toContainText('revoked');

  await page.getByRole('link', { name: 'Destinations' }).click();
  await expect(page.getByText('None yet.')).toBeVisible();

  // Log out: the session is gone on the server too.
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL('/login');
  await page.goto('/jobs');
  await expect(page).toHaveURL('/login');
});

test('the user logs back in and sees the cancelled job', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('wrong password');
  await page.getByRole('button', { name: 'Log in', exact: true }).click();
  await expect(page.locator('form .text-red-700')).toBeVisible();
  await expect(page).toHaveURL('/login');

  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Log in', exact: true }).click();
  await expect(page).toHaveURL('/dashboard');
  await page.getByRole('link', { name: 'Jobs' }).click();
  await expect(page.getByRole('link', { name: /quiz · 1 questions/ })).toContainText('cancelled');
});

test('the read-only demo account', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('button', { name: 'Log in as the demo user' }).click();
  await expect(page).toHaveURL('/jobs');
  await expect(page.getByText('You are in the read-only demo account.')).toBeVisible();
  await page.getByRole('link', { name: 'API keys' }).click();
  await expect(page.getByLabel('Key name')).toBeHidden();
});
