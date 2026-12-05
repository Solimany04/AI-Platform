# Angular website: parity checklist and how to switch

The website in `frontend/` moved from Next.js to Angular 22 (D-36) on the
`angular-dashboard` branch, in five pull requests (A1 to A5). `main` and
anything running from it stay on Next.js until that branch is merged.
The Django backend did not change.

## Parity checklist

Every Next.js page and behaviour, and the test that checks it.
Unit tests are in `frontend/src/**/*.spec.ts`; end-to-end (e2e) tests in
`frontend/e2e/` (fake API) and `frontend/e2e-live/` (real Django).

| Route | Behaviour kept | Checked by |
| --- | --- | --- |
| `/` | Title, tagline, Sign up and Log in links, "API is up" / "not reachable" | `api-status.spec.ts`, `e2e/auth.spec.ts`, `e2e-live` |
| `/login` | Email + password, Django field errors under each field, demo login button opening `/jobs`, "server may be waking up" message | `login-page.spec.ts`, `e2e/auth.spec.ts`, `e2e-live` |
| `/signup` | Same form, `new-password` autocomplete, errors, opens `/dashboard` | `signup-page.spec.ts`, `e2e/auth.spec.ts`, `e2e-live` |
| all private pages | Logged-out visitors go to `/login`; nav with the current section in bold; Log out; demo banner | `auth.guard.spec.ts`, `shell.spec.ts`, `e2e/auth.spec.ts` |
| `/dashboard` | Signed-in email; workers with OS, version, available models, status; Add a worker shows the pair command (with `--server` when set); Revoke; refresh every 5 s, every 3 s while pairing | `workers-panel.spec.ts`, `e2e/dashboard.spec.ts` |
| `/jobs` | New quiz job by text or .txt; active bots ticked; "Only this website" link; server errors; list with count, Telegram source, time, status; refresh every 5 s | `new-quiz-form.spec.ts`, `job-list.spec.ts`, `e2e/jobs.spec.ts`, `e2e-live` |
| `/jobs/:id` | Status, details, Telegram source, waiting hint, progress bar, error text, deliveries with wording per status and Retry, polls with the right answer and explanation, progress log, Cancel; refresh every 3 s while open | `job-page.spec.ts`, `delivery-text.spec.ts`, `e2e/jobs.spec.ts`, `e2e-live` |
| `/scripts` | Sample script link, upload with notes, active badge, View/Hide code, Use this version | `scripts-page.spec.ts`, `e2e/scripts.spec.ts`, `e2e-live` |
| `/destinations` | Connect a bot (trimmed token), "pick a chat" steps with the bot link, Find my chats, Use this chat, ready badge with chat, Remove | `destinations-page.spec.ts`, `e2e/destinations.spec.ts` |
| `/api-keys` | Docs link, create, key shown once with Copy, I saved it, list with prefix and dates, revoked struck through, Revoke; demo can only look | `api-keys-page.spec.ts`, `e2e/api-keys.spec.ts`, `e2e-live` |
| everywhere | Session cookie + CSRF token on one domain, no CORS (D-17) | `csrf.interceptor.spec.ts`, `e2e/fake-api.ts` (rejects a write without the token), `e2e-live` |

Two small differences, both fixes:

- Dashboard: the "Waiting for your PC..." box now always closes when the
  new PC appears (Next.js could miss it when the 5-second refresh saw the
  PC first).
- Unknown URLs go to the home page instead of a 404 page.

## How to switch

1. Merge the five PRs into `angular-dashboard` in order (A1 to A5), each
   after its CI is green.
2. Open a PR from `angular-dashboard` into `main`, check CI, then merge it.
3. On your PC: install Node.js 22 LTS if `node -v` shows less than 22,
   then run `stop.bat` and `start.bat`. `start.bat` pulls the new code and
   runs `npm install` in `frontend/` by itself. The website is still
   `http://localhost:3000`.
4. Only if the site is on Vercel: in the project settings, set the
   Framework Preset to Angular (or leave it to `frontend/vercel.json`).
   `BACKEND_URL` is no longer read; the Django address is the
   `destination` in `frontend/vercel.json`, so change it there if Django
   is not at `https://ai-platform-api.onrender.com`.

To go back, revert the merge commit on `main`; the Next.js code returns
as it was.
