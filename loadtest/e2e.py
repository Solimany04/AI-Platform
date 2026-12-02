"""
Scenario 3: end to end, from API submit to claim to result. Not product code.

Starts the fake workers (fake_worker.py), submits --jobs jobs through the
API with --concurrency parallel clients, waits until every job finished,
then reads the database for the numbers:

- throughput: finished jobs per minute, first submit to last finish
- latency per job: queued_at to finished_at, p50 / p95 / p99
- duplicate claims: a job started more than once (must be 0)

Scenario 1 leaves its jobs queued (no workers run there). The fake workers
would take those first, oldest first, and this run's jobs would wait behind
them. So queued jobs of the test accounts are cancelled before the start.

    python loadtest/e2e.py --server http://localhost:8000 --jobs 2000 --concurrency 20

It needs the same DATABASE_URL as the server (it reads the results there).
"""

import argparse
import asyncio
import json
import statistics
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

from django_setup import setup

setup()

import fake_worker  # noqa: E402
from django.db.models import Count, Q  # noqa: E402
from django.utils import timezone  # noqa: E402
from jobs.models import Job  # noqa: E402

QUESTIONS = "What is 2 + 2?\nA) 3\nB) 4\nAnswer: B"


def submit(server, api_key):
    request = urllib.request.Request(
        f"{server}/api/v1/jobs/",
        data=json.dumps({"task_type": "quiz", "text": QUESTIONS}).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                 "Idempotency-Key": str(uuid.uuid4())},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())["id"]


def percentile(values, pct):
    return statistics.quantiles(values, n=100, method="inclusive")[pct - 1] if len(values) > 1 else values[0]


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="http://localhost:8000")
    parser.add_argument("--jobs", type=int, default=1000)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()

    accounts = json.loads(fake_worker.ACCOUNTS.read_text())
    leftovers = await asyncio.to_thread(cancel_leftovers, [a["email"] for a in accounts])
    if leftovers:
        print(f"Cancelled {leftovers} queued jobs left from an earlier run.")
    tokens = [t for a in accounts for t in a["worker_tokens"]]
    ws_server = args.server.replace("http", "ws", 1)
    stop_at = time.monotonic() + args.timeout
    workers = [asyncio.create_task(fake_worker.run_worker(ws_server, t, stop_at)) for t in tokens]
    await asyncio.sleep(2)  # let the workers connect

    print(f"Submitting {args.jobs} jobs with {args.concurrency} clients to {len(tokens)} fake workers...")
    keys = [accounts[i % len(accounts)]["api_key"] for i in range(args.jobs)]
    with ThreadPoolExecutor(args.concurrency) as pool:
        job_ids = await asyncio.gather(
            *(asyncio.get_running_loop().run_in_executor(pool, submit, args.server, key) for key in keys)
        )

    while time.monotonic() < stop_at:
        open_jobs = await asyncio.to_thread(
            lambda: Job.objects.filter(pk__in=job_ids, status__in=Job.OPEN_STATUSES).count()
        )
        if open_jobs == 0:
            break
        await asyncio.sleep(1)
    for task in workers:
        task.cancel()

    report = await asyncio.to_thread(build_report, job_ids)
    print(json.dumps(report, indent=2))
    return 1 if report["duplicate_claims"] or report["unfinished"] else 0


def cancel_leftovers(emails):
    return Job.objects.filter(user__email__in=emails, status=Job.Status.QUEUED).update(
        status=Job.Status.CANCELLED, finished_at=timezone.now()
    )


def build_report(job_ids):
    jobs = list(Job.objects.filter(pk__in=job_ids).values("status", "queued_at", "finished_at"))
    done = [j for j in jobs if j["status"] == Job.Status.SUCCEEDED]
    latencies_ms = sorted((j["finished_at"] - j["queued_at"]).total_seconds() * 1000 for j in done)
    window = (max(j["finished_at"] for j in done) - min(j["queued_at"] for j in done)).total_seconds()
    # A job's worker logs "Started on <worker>." each time it is claimed.
    duplicates = (
        Job.objects.filter(pk__in=job_ids)
        .annotate(starts=Count("events", filter=Q(events__message__startswith="Started on")))
        .filter(starts__gt=1)
        .count()
    )
    return {
        "jobs": len(job_ids),
        "succeeded": len(done),
        "unfinished": len(jobs) - len(done),
        "duplicate_claims": duplicates,
        "seconds": round(window, 1),
        "jobs_per_minute": round(len(done) / window * 60, 1),
        "latency_ms_p50": round(percentile(latencies_ms, 50)),
        "latency_ms_p95": round(percentile(latencies_ms, 95)),
        "latency_ms_p99": round(percentile(latencies_ms, 99)),
    }


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
