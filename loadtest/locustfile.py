"""
Load test for the public API (/api/v1/). Not product code.

Scenarios, picked with --tags:
  submit   POST /api/v1/jobs/ with an Idempotency-Key            (scenario 1)
  read     GET the job list and job details                      (scenario 2)
Run both at once without --tags. Scenario 3, end to end, is e2e.py.

    locust -f loadtest/locustfile.py --host http://localhost:8000 \
        --headless -u 50 -r 10 -t 2m --tags submit --csv loadtest/results/submit

Each simulated user takes one seeded account (seed.py) and its API key.
Raise the API rate limits for the run (API_RATE_LIMIT and
API_JOB_CREATE_RATE_LIMIT), or the test measures the 429s instead.
"""

import itertools
import json
import random
import uuid
from pathlib import Path

from locust import HttpUser, between, tag, task

ACCOUNTS = json.loads((Path(__file__).resolve().parent / "accounts.json").read_text())
_next_account = itertools.cycle(ACCOUNTS)
QUESTIONS = "What is 2 + 2?\nA) 3\nB) 4\nAnswer: B\n\nCapital of Egypt?\nA) Cairo\nB) Giza\nAnswer: A"


class ApiUser(HttpUser):
    wait_time = between(0.1, 0.5)

    def on_start(self):
        self.account = next(_next_account)
        self.client.headers["Authorization"] = f"Bearer {self.account['api_key']}"

    @tag("submit")
    @task(1)
    def submit_job(self):
        self.client.post(
            "/api/v1/jobs/",
            json={"task_type": "quiz", "text": QUESTIONS},
            headers={"Idempotency-Key": str(uuid.uuid4())},
            name="POST /api/v1/jobs/",
        )

    @tag("read")
    @task(3)
    def list_jobs(self):
        self.client.get("/api/v1/jobs/?page_size=20", name="GET /api/v1/jobs/")

    @tag("read")
    @task(3)
    def job_detail(self):
        job_id = random.choice(self.account["sample_job_ids"])
        self.client.get(f"/api/v1/jobs/{job_id}/", name="GET /api/v1/jobs/{id}/")
