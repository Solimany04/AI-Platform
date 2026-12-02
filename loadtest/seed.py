"""
Creates the load-test accounts and data, and writes them to accounts.json.

Each account gets: an active quiz script, an API key, WORKERS_PER_ACCOUNT
paired workers with known tokens (for fake_worker.py), and HISTORY_JOBS
finished jobs, so list and detail reads run against a realistic table.

    python loadtest/seed.py --accounts 20 --history 500

Run it against the load-test database only. It deletes the earlier
load-test accounts (emails ending in @loadtest.invalid) first.
"""

import argparse
import hashlib
import json
import random
import secrets
from datetime import timedelta
from pathlib import Path

from django_setup import setup

setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.utils import timezone  # noqa: E402

from api.models import ApiKey  # noqa: E402
from jobs.models import Attachment, Job, JobEvent, Result, Script, TaskType  # noqa: E402
from workers.models import Worker, hash_token  # noqa: E402

User = get_user_model()
OUT = Path(__file__).resolve().parent / "accounts.json"
DOMAIN = "@loadtest.invalid"
SCRIPT = "def run(text, llm):\n    return []\n"
POLL = {"question": "2 + 2?", "options": ["3", "4"], "correct_option_id": 1}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts", type=int, default=20)
    parser.add_argument("--workers-per-account", type=int, default=2)
    parser.add_argument("--history", type=int, default=500, help="finished jobs per account")
    args = parser.parse_args()

    # Jobs first: a script that ran a job is protected from deletion.
    Job.objects.filter(user__email__endswith=DOMAIN).delete()
    User.objects.filter(email__endswith=DOMAIN).delete()  # then scripts, keys, workers with the users
    quiz = TaskType.objects.get(slug="quiz")
    accounts = []
    for n in range(args.accounts):
        user = User.objects.create_user(email=f"user{n}{DOMAIN}", password=secrets.token_urlsafe(16))
        Script.upload(user, quiz, SCRIPT)
        _, raw_key = ApiKey.issue(user, "load test")
        tokens = []
        for w in range(args.workers_per_account):
            token = Worker.new_token()
            Worker.objects.create(user=user, name=f"fake-{n}-{w}", os="linux", app_version="loadtest",
                                  token_hash=hash_token(token))
            tokens.append(token)
        job_ids = make_history(user, quiz, args.history)
        accounts.append({"email": user.email, "api_key": raw_key, "worker_tokens": tokens,
                         "sample_job_ids": random.sample(job_ids, min(50, len(job_ids)))})
        print(f"account {n + 1}/{args.accounts}: {args.history} finished jobs")

    OUT.write_text(json.dumps(accounts, indent=2))
    print(f"Wrote {OUT} ({len(accounts)} accounts). Keep it private: it holds API keys and worker tokens.")


def make_history(user, quiz, count):
    """Finished jobs with an input, events and a result, written in bulk."""
    now = timezone.now()
    jobs = [
        Job(user=user, task_type=quiz, status=Job.Status.SUCCEEDED, source=Job.Source.API,
            params={"question_count": 1}, finished_at=now - timedelta(minutes=i))
        for i in range(count)
    ]
    Job.objects.bulk_create(jobs, batch_size=1000)
    content = b"What is 2 + 2?\nA) 3\nB) 4\nAnswer: B"
    Attachment.objects.bulk_create(
        [Attachment(job=j, kind="quiz_source", content=content, original_name="q.txt", size_bytes=len(content),
                    sha256=hashlib.sha256(content).hexdigest()) for j in jobs], batch_size=1000)
    JobEvent.objects.bulk_create(
        [JobEvent(job=j, message=m) for j in jobs for m in ("Queued.", "Started on fake.", "Done: 1 poll ready.")],
        batch_size=3000)
    Result.objects.bulk_create([Result(job=j, output=[POLL]) for j in jobs], batch_size=1000)
    return [str(j.id) for j in jobs]


if __name__ == "__main__":
    main()
