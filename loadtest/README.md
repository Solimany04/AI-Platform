# Load test

Measures the backend, not the model: simulated PC workers answer every job
at once, so the numbers show the API, the job claim, the WebSockets and the
database. Not product code. Results go in `docs/performance.md`, and only
numbers measured this way go on a CV.

## One-time setup (Windows, in the repo folder)

```bat
stop.bat
py -3.12 -m venv loadtest\.venv
loadtest\.venv\Scripts\pip install -r loadtest\requirements.txt -r backend\requirements.txt
```

## Run

1. Start the full stack in Docker. It uses the local `db` container, never
   Neon, and raises the API rate limits for the test:

   ```bat
   docker compose -f docker-compose.yml -f docker-compose.loadtest.yml up -d --build --wait
   ```

2. Point the scripts at that database and seed it (20 accounts, 2 fake
   workers each, 500 finished jobs each = 10,000 jobs in the table):

   ```bat
   set DJANGO_SECRET_KEY=loadtest-only-not-secret
   set DATABASE_URL=postgres://aiplatform:aiplatform@localhost:5432/aiplatform
   loadtest\.venv\Scripts\python loadtest\seed.py --accounts 20 --history 500
   ```

3. Scenario 1, job submission (50 users, 2 minutes):

   ```bat
   mkdir loadtest\results
   loadtest\.venv\Scripts\locust -f loadtest\locustfile.py --host http://localhost:8000 --headless -u 50 -r 10 -t 2m --tags submit --csv loadtest\results\submit
   ```

4. Scenario 2, list and detail reads: the same with `--tags read --csv loadtest\results\read`.

5. Scenario 3, end to end (submit, claim, result) with the 40 fake workers:

   ```bat
   loadtest\.venv\Scripts\python loadtest\e2e.py --jobs 2000 --concurrency 20
   ```

   It prints jobs per minute, latency p50/p95/p99 and the duplicate-claim
   count, which must be 0. It exits with an error otherwise.

6. Before and after: the server runs 4 processes (`WEB_CONCURRENCY`).
   To compare with one process, run the read scenario twice on the same
   data, restarting only the server in between. Reads change nothing, so
   both runs see the same database. One command per line:

   ```bat
   set WEB_CONCURRENCY=1
   docker compose -f docker-compose.yml -f docker-compose.loadtest.yml up -d --wait backend
   loadtest\.venv\Scripts\locust -f loadtest\locustfile.py --host http://localhost:8000 --headless -u 50 -r 10 -t 2m --tags read --csv loadtest\results\read-1-process
   set WEB_CONCURRENCY=4
   docker compose -f docker-compose.yml -f docker-compose.loadtest.yml up -d --wait backend
   loadtest\.venv\Scripts\locust -f loadtest\locustfile.py --host http://localhost:8000 --headless -u 50 -r 10 -t 2m --tags read --csv loadtest\results\read-4-processes
   ```

7. Stop it: `docker compose -f docker-compose.yml -f docker-compose.loadtest.yml down`.
   Add `-v` to also delete the load-test database.

Locust prints requests per second and the 50%, 95% and 99% columns; the
CSV files keep them. Copy the numbers into `docs/performance.md` with the
date, and close other heavy apps first, since they share the CPU.

`loadtest/accounts.json` holds API keys and worker tokens for the test
accounts. It is in `.gitignore`; never commit it.
