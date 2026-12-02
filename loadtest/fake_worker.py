"""
Simulated PC workers for the load test. Not product code.

Each fake worker connects to /ws/worker/ with a seeded token, the same way
the real CLI does, asks for jobs, and answers each one at once with a
canned result. That takes the LLM out of the picture, so the test measures
the server: claiming, dispatch, WebSocket traffic and the database.

    python loadtest/fake_worker.py --server ws://localhost:8000 --seconds 120

At the end it prints how many jobs each worker ran and checks that no job
was handed to two workers (the claim uses SELECT ... FOR UPDATE SKIP
LOCKED, jobs/dispatch.py). It exits with status 1 on a duplicate.
"""

import argparse
import asyncio
import json
import time
from collections import Counter
from pathlib import Path

from websockets.asyncio.client import connect

ACCOUNTS = Path(__file__).resolve().parent / "accounts.json"
CANNED = [{"question": "2 + 2?", "options": ["3", "4"], "correct_option_id": 1}]
claimed = Counter()  # job id -> how many times a worker received it


async def run_worker(server, token, stop_at):
    url = f"{server.rstrip('/')}/ws/worker/"
    done = 0
    async with connect(url, additional_headers={"Authorization": f"Bearer {token}"}, max_size=2**22) as ws:
        json.loads(await ws.recv())  # welcome
        await ws.send(json.dumps({"type": "job_request"}))
        last_beat = time.monotonic()
        while time.monotonic() < stop_at:
            try:
                message = json.loads(await asyncio.wait_for(ws.recv(), timeout=1))
            except TimeoutError:
                message = None
            if time.monotonic() - last_beat > 25:
                await ws.send(json.dumps({"type": "heartbeat"}))
                last_beat = time.monotonic()
            if message is None:
                await ws.send(json.dumps({"type": "job_request"}))  # in case a wake-up was missed
                continue
            kind = message.get("type")
            if kind == "job":
                claimed[message["job_id"]] += 1
                await ws.send(json.dumps({"type": "job_result", "job_id": message["job_id"], "output": CANNED}))
                done += 1
                await ws.send(json.dumps({"type": "job_request"}))
            elif kind == "jobs_available":
                await ws.send(json.dumps({"type": "job_request"}))
    return done


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="ws://localhost:8000")
    parser.add_argument("--seconds", type=int, default=120)
    args = parser.parse_args()

    accounts = json.loads(ACCOUNTS.read_text())
    tokens = [token for account in accounts for token in account["worker_tokens"]]
    stop_at = time.monotonic() + args.seconds
    print(f"{len(tokens)} fake workers for {args.seconds} s")
    results = await asyncio.gather(*(run_worker(args.server, t, stop_at) for t in tokens), return_exceptions=True)

    errors = [r for r in results if isinstance(r, Exception)]
    duplicates = {job: n for job, n in claimed.items() if n > 1}
    print(f"jobs run: {sum(r for r in results if isinstance(r, int))}, distinct: {len(claimed)}, "
          f"duplicate claims: {len(duplicates)}, worker errors: {len(errors)}")
    for err in errors[:5]:
        print("  error:", repr(err))
    return 1 if duplicates else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
