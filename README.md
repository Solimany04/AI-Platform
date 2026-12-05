# AI Platform

[![CI](https://github.com/Solimany04/AI-Platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Solimany04/AI-Platform/actions/workflows/ci.yml)

Bring-your-own-compute AI task platform: you queue tasks on the website,
your own computer runs them with a local model, and results reach you on
Telegram, the dashboard or a webhook.

## Layout

| Folder | What it is |
| --- | --- |
| `backend/` | Django core: REST API, accounts, jobs; Channels for the worker WebSocket |
| `frontend/` | Angular website; forwards `/api` to Django so both share one domain |
| `worker/` | Python CLI that runs jobs on your PC with a built-in local model |
| `examples/` | Sample quiz script (`run(text, llm)`) and sample questions to try a quiz job |

## Run it on Windows with one click

Needs Python 3.12, Node.js 22+, Git and Docker Desktop (for Redis and the
Celery worker). The database is the free Neon one.

1. Double-click `start.bat`. It gets the latest code, installs what is
   missing (first run only), updates the database and the demo account,
   starts Redis and the Celery worker in Docker, then opens the server,
   the website and the PC worker in their own windows, and the website in
   your browser.
2. First run only: paste your Neon connection string when asked (it is
   saved in `backend/.env`, which is never committed), and sign up on the
   website. The worker window links this PC to your account by itself
   (`python manage.py pairing_code`); with more than one account it asks
   for your email.
3. Double-click `stop.bat` to close everything.

### Quizzes from Telegram

`start.bat` also opens a free Cloudflare quick tunnel (no account; it
downloads `cloudflared` into `tools/` on the first run) and points every
bot on your Destinations page at it. Then anyone can message your bot:

- `/quiz` followed by questions, or a `.txt` file: the quiz runs on your PC
  with your active script, and the polls go back to that chat.
- `/help`: how to use it.

If your PC is off, Telegram keeps the messages for up to 24 hours. Only the
webhook is reachable through the tunnel; the website stays on your PC.
Without the tunnel (`TELEGRAM_WEBHOOK_URL` empty), bots only send polls.

## Run it locally

You need Python 3.12+, Node 22+ and Docker (for PostgreSQL and Redis).

```bash
# 1. Database and Redis
docker compose up -d db redis

# 2. Backend (http://127.0.0.1:8000)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser   # optional, for /admin
python manage.py runserver

# 3. Celery worker (sends polls to Telegram), in a second terminal
cd backend && celery -A config worker -l info

# 4. Frontend (http://localhost:3000), in a second terminal
cd frontend
npm install
npm run dev
```

The home page says "API is up" when the frontend reaches Django.

## Public API

Other apps can submit jobs with an API key (`/api/v1/`). Make a key on the
website, then:

```bash
curl -X POST http://localhost:8000/api/v1/jobs/ \
  -H "Authorization: Bearer aip_your_key_here" \
  -H "Idempotency-Key: $(uuidgen)" \
  -H "Content-Type: application/json" \
  -d '{"task_type": "quiz", "text": "What is 2 + 2?\nA) 3\nB) 4\nAnswer: B"}'
```

Send the same `Idempotency-Key` again on a retry and you get the first job
back instead of a second one. Interactive docs: http://localhost:8000/api/v1/docs/

## Load test

`loadtest/` holds a Locust load test with simulated PC workers that runs
against the full Docker stack. How to run it: `loadtest/README.md`.
Measured results: `docs/performance.md`.

## Tests

```bash
cd backend && pytest
cd frontend && npm run lint && npm run test:ci && npm run build
cd frontend && npm run e2e   # end-to-end tests in a real browser
cd frontend && npm run e2e:live   # the same browser on the real Django API (needs the database)
```

## Deploy (free)

The live demo runs on three free services (D-23): the website on Vercel,
Django on Render and PostgreSQL on Neon. Both Vercel and Render redeploy
by themselves after a merge to `main` once CI passes.

1. **Neon**: create a project in the Frankfurt region. Under "Connect",
   turn connection pooling off and copy the connection string.
2. **Render**: New > Blueprint, pick this repo. `render.yaml` creates the
   `ai-platform-api` service and asks for:
   - `DATABASE_URL`: the Neon string
   - `FIELD_ENCRYPTION_KEY`: make one with the command in `backend/.env.example`; keep a copy
   - `DJANGO_CSRF_TRUSTED_ORIGINS`: the Vercel address, e.g. `https://ai-platform.vercel.app`
   - `DJANGO_SUPERUSER_EMAIL` and `DJANGO_SUPERUSER_PASSWORD`: your login for `/admin/` on the Render address
3. **Vercel**: import the repo and set Root Directory to `frontend`.
   `frontend/vercel.json` sets the Angular build and forwards `/api` to
   the Render address; change its `destination` if yours differs. To wait
   for CI, turn on Deployment Checks in the project settings.

Each Render build runs migrations and rebuilds the read-only demo account
(`python manage.py seed_demo`); its login is shown on the login page. PC
workers pair with the Render address, because Vercel cannot forward
WebSockets. The free server sleeps after 15 idle minutes, so the first
visit after that takes about a minute.
