# Performance

Measured with the load-test kit in `loadtest/` (see its README). The model
is simulated (fake workers answer at once), so these numbers are the
backend's: API, job claim, WebSockets and PostgreSQL.

Only numbers in this file may be quoted. Nothing here is estimated or
rounded up; an empty cell means it was not measured yet.

## Setup

| Item | Value |
| --- | --- |
| Date | 2026-12-02 |
| Machine | i7-10870H laptop, Windows, Docker Desktop |
| Stack | `docker-compose.yml` + `docker-compose.loadtest.yml`: Daphne (1 process) for the results below, PostgreSQL 16, Redis 7, Celery worker |
| Data | 20 accounts, 10,000 finished jobs (`seed.py --accounts 20 --history 500`) |
| Fake workers | 40 (2 per account) |

## Results

| Scenario | Command | Requests/s | p50 ms | p95 ms | p99 ms | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| 1. Submit jobs | `locust ... -u 50 -t 2m --tags submit` | 32.18 | 1200 | 1500 | 2600 | 0 of 3839 |
| 2. List and detail reads | `locust ... -u 50 -t 2m --tags read` | 50.96 | 640 | 860 | 1400 | 0 of 6083 |

| Scenario | Command | Jobs/min | p50 ms | p95 ms | p99 ms | Duplicate claims |
| --- | --- | --- | --- | --- | --- | --- |
| 3. End to end | `e2e.py --jobs 2000 --concurrency 20` | 517.4 | 806 | 1457 | 1748 | 0 of 2000 |

Scenarios 2 and 3 ran on a freshly seeded database, read first, then end to
end (2000 of 2000 jobs succeeded in 231.9 s). Scenario 2 per endpoint: job
list p50 620 ms, p95 940 ms; job detail p50 650 ms, p95 830 ms.

Scenario 1 was run twice on 2026-12-02. The table has the first run, on a
freshly seeded database. The second run, with the first run's 3839 jobs
still queued: 31.18 requests/s, p50 1300 ms, p95 1700 ms, p99 2500 ms,
0 errors in 3726 requests.

## Before and after

One change the numbers point to, measured before and after on the same
machine and data.

Scenario 2 (list and detail reads), 2026-12-02, same database for both
runs (README step 6).

| Server processes | Requests/s | p50 ms | p95 ms | p99 ms | Errors |
| --- | --- | --- | --- | --- | --- |
| 1 (before) | 52.94 | 610 | 770 | 1300 | 0 of 6325 |
| 4 (after) | 120.00 | 75 | 240 | 340 | 0 of 14324 |

Why this change: reading one job by its id took as long as reading a page
of the list (p50 650 ms and 620 ms in scenario 2). A lookup by primary key
is cheap for PostgreSQL, so most of the time is likely spent waiting for
the one server process, not in the database. Both runs use uvicorn, so the only
difference is the number of processes. With 4, the same 50 users got 120.00
requests/s through instead of 52.94, and p95 fell from 770 ms to 240 ms.

## Found by the load test

- 2026-12-02: idle PC worker WebSockets dropped about 5 seconds after going
  quiet, with "Timeout reading from redis" (channels-redis 4.3 with
  redis-py 8). Jobs those workers had claimed stayed "running" until the
  stuck-job reaper queued them again. Fixed by keeping redis-py below 8; a
  regression test checks it against real Redis in CI.
- 2026-12-02: the first end-to-end run measured its 2000 jobs only after
  the fake workers had worked through the 7565 jobs that the two scenario-1
  runs left queued (the claim takes the oldest queued job first). Its
  numbers (205.2 jobs/min, p50 390044 ms) describe that backlog, not the
  scenario, so they are not in the table; the run in the table was repeated on a
  fresh database. `e2e.py` now cancels the test accounts' queued jobs
  before it starts.
