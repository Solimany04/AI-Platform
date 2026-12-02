# Performance

Measured with the load-test kit in `loadtest/` (see its README). The model
is simulated (fake workers answer at once), so these numbers are the
backend's: API, job claim, WebSockets and PostgreSQL.

Only numbers in this file may be quoted. Nothing here is estimated or
rounded up; an empty cell means it was not measured yet.

## Setup

| Item | Value |
| --- | --- |
| Date | not run yet |
| Machine | i7-10870H laptop, Windows, Docker Desktop |
| Stack | `docker-compose.yml` + `docker-compose.loadtest.yml`: Daphne (1 process), PostgreSQL 16, Redis 7, Celery worker |
| Data | 20 accounts, 10,000 finished jobs (`seed.py --accounts 20 --history 500`) |
| Fake workers | 40 (2 per account) |

## Results

| Scenario | Command | Requests/s | p50 ms | p95 ms | p99 ms | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| 1. Submit jobs | `locust ... -u 50 -t 2m --tags submit` | | | | | |
| 2. List and detail reads | `locust ... -u 50 -t 2m --tags read` | | | | | |

| Scenario | Command | Jobs/min | p50 ms | p95 ms | p99 ms | Duplicate claims |
| --- | --- | --- | --- | --- | --- | --- |
| 3. End to end | `e2e.py --jobs 2000 --concurrency 20` | | | | | |

## Before and after

One change the numbers point to, measured before and after on the same
machine and data.

| Change | Scenario | p95 before | p95 after |
| --- | --- | --- | --- |
| not done yet | | | |

## Found by the load test

- 2026-12-02: idle PC worker WebSockets dropped about 5 seconds after going
  quiet, with "Timeout reading from redis" (channels-redis 4.3 with
  redis-py 8). Jobs those workers had claimed stayed "running" until the
  stuck-job reaper queued them again. Fixed by keeping redis-py below 8; a
  regression test checks it against real Redis in CI.
