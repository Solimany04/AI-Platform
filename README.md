# AI Platform

[![CI](https://github.com/Solimany04/AI-Platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Solimany04/AI-Platform/actions/workflows/ci.yml)

Bring-your-own-compute AI task platform: you queue tasks on the website,
your own computer runs them with a local model, and results reach you on
Telegram, the dashboard or a webhook.

## Layout

| Folder | What it is |
| --- | --- |
| `backend/` | Django core: REST API, accounts, jobs; Channels for the worker WebSocket |
| `frontend/` | Next.js website; forwards `/api` to Django so both share one domain |
| `worker/` | Python CLI that runs jobs on your PC with a built-in local model |
| `examples/` | Sample quiz script (`run(text, llm)`) and sample questions to try a quiz job |

## Run it locally

You need Python 3.12+, Node 20+ and Docker (for PostgreSQL).

```bash
# 1. Database
docker compose up -d

# 2. Backend (http://127.0.0.1:8000)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser   # optional, for /admin
python manage.py runserver

# 3. Frontend (http://localhost:3000), in a second terminal
cd frontend
npm install
npm run dev
```

The home page says "API is up" when the frontend reaches Django.

## Tests

```bash
cd backend && pytest
cd frontend && npm run lint && npm run build
```
