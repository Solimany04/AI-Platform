# Frontend

Angular 22 single-page app for the AI Platform website (D-36). It talks to
the Django REST API through `/api` on the same domain, with Django's
session cookie and CSRF token (D-17).

```bash
npm install
npm run dev        # http://localhost:3000, forwards /api to Django on :8000
```

Set `BACKEND_URL` if Django is not on `http://127.0.0.1:8000`
(see `proxy.conf.mjs`). Needs Node.js 22 or newer. In production,
`vercel.json` forwards `/api` instead. How this app replaced the Next.js
one, page by page: [docs/angular-migration.md](../docs/angular-migration.md).

## Checks

| Command | What it does |
| --- | --- |
| `npm run lint` | angular-eslint, including template accessibility rules |
| `npm run test:ci` | Vitest unit tests, once (`npm test` keeps watching) |
| `npm run build` | Production build into `dist/` |
| `npm run e2e` | Playwright tests in a real Chromium, against a fake API (no Django needed) |
| `npm run e2e:live` | Playwright smoke test on the real Django API; starts Django and the dev server itself (set `DJANGO_PYTHON` to your venv's python) |

The first `npm run e2e` on a machine needs the browser:
`npx playwright install chromium`.

## Layout

| Folder | What it holds |
| --- | --- |
| `src/app/core/api/` | API types (`models.ts`), the CSRF interceptor, error helpers |
| `src/app/core/auth/` | `AuthService` (who is logged in) and `authGuard` |
| `src/app/layout/` | `Shell`: nav bar, log out, demo banner around the private pages |
| `src/app/pages/` | One folder per page; each page is a lazy-loaded chunk |
| `src/app/shared/` | Tailwind class strings, the `localTime` pipe, small shared components |
| `src/testing/` | Sample API answers for unit tests |
| `e2e/` | Playwright tests and `fake-api.ts`, an in-browser stand-in for Django |
| `e2e-live/` | Smoke test on the real Django API |

## How it is built

- Standalone components, zoneless change detection, OnPush (the Angular 22 default).
- Signals hold page state; RxJS does HTTP and polling.
- Typed reactive forms.
- Tailwind CSS 4, with the same classes as the Next.js pages it replaces.
