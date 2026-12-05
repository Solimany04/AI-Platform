import { expect, PASSWORD, test } from './fake-api';

test.describe('home, sign up and log in', () => {
  test('home page links to sign up and log in and checks the API', async ({ page, api }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { name: 'AI Platform' })).toBeVisible();
    await expect(page.getByText('API is up')).toBeVisible();
    await page.getByRole('link', { name: 'Log in' }).click();
    await expect(page).toHaveURL('/login');

    api.up = false;
    await page.goto('/');
    await expect(
      page.getByText('API is not reachable. Is Django running on port 8000?'),
    ).toBeVisible();
  });

  test('a logged-out visitor is sent to the login page', async ({ page }) => {
    await page.goto('/dashboard');
    await expect(page).toHaveURL('/login');
    await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible();
  });

  test('log in, see the dashboard, log out', async ({ page, api }) => {
    await page.goto('/login');
    await page.getByLabel('Email').fill('sara@example.com');
    await page.getByLabel('Password').fill('wrong');
    await page.getByRole('button', { name: 'Log in', exact: true }).click();
    await expect(page.getByText('Wrong email or password.')).toBeVisible();

    await page.getByLabel('Password').fill(PASSWORD);
    await page.getByRole('button', { name: 'Log in', exact: true }).click();
    await expect(page).toHaveURL('/dashboard');
    await expect(page.getByText('Signed in as sara@example.com.')).toBeVisible();
    // The CSRF cookie was fetched and sent back on the login POST.
    expect(api.writes.map((w) => w.path)).toEqual(['/api/auth/login/', '/api/auth/login/']);

    await page.getByRole('button', { name: 'Log out' }).click();
    await expect(page).toHaveURL('/login');
    await page.goto('/dashboard');
    await expect(page).toHaveURL('/login');
  });

  test('sign up shows field errors, then creates the account', async ({ page }) => {
    await page.goto('/signup');
    await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible();
    await page.getByLabel('Email').fill('sara@example.com');
    await page.getByLabel('Password').fill('longenough');
    await page.getByRole('button', { name: 'Sign up' }).click();
    await expect(page.getByText('A user with that email already exists.')).toBeVisible();

    await page.getByLabel('Email').fill('new@example.com');
    await page.getByLabel('Password').fill('short');
    await page.getByRole('button', { name: 'Sign up' }).click();
    await expect(page.getByText('This password is too short.')).toBeVisible();

    await page.getByLabel('Password').fill('longenough');
    await page.getByRole('button', { name: 'Sign up' }).click();
    await expect(page).toHaveURL('/dashboard');
    await expect(page.getByText('Signed in as new@example.com.')).toBeVisible();
  });

  test('the demo button logs in read-only and shows the banner', async ({ page }) => {
    await page.goto('/login');
    await page.getByRole('button', { name: 'Log in as the demo user' }).click();
    await expect(page).toHaveURL('/jobs');
    await expect(page.getByText('You are in the read-only demo account.')).toBeVisible();
    await page.getByRole('link', { name: 'create your own account' }).click();
    await expect(page).toHaveURL('/signup');
  });
});
