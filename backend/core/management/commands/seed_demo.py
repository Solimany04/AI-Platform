"""
Builds the public demo account (D-24) from scratch: a read-only user with
the sample quiz script, an offline "Demo PC" worker and one finished quiz
job with its polls, so recruiters see real results without running a PC.

Safe to run on every deploy: the demo user's old data is deleted first, so
the demo always looks the same. Chat summary samples arrive with M4.
"""

import hashlib
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from jobs.models import Attachment, Job, JobEvent, Result, Script, TaskType
from jobs.polls import clean_polls
from workers.models import LocalModel, Worker, hash_token

SCRIPT_PATH = Path(settings.BASE_DIR).parent / "examples" / "quiz_script.py"

QUESTIONS = """What is the capital of Egypt?
A) Alexandria
B) Cairo
C) Giza
Answer: B

Which planet is known as the Red Planet?
1- Venus
2- Mars
3- Jupiter
Answer: Mars
Explanation: Iron oxide on its surface makes it look red.

ما هي أكبر قارة في العالم من حيث المساحة؟
أ) أفريقيا
ب) آسيا
ج) أوروبا
الإجابة: ب

In Python, which keyword defines a function?
A) func
B) def
C) lambda
D) define
Answer: B

Which HTTP status code means "Not Found"?
a. 200
b. 301
c. 404
d. 500
Answer: c
Explanation: 4xx codes are client errors; 404 means the page does not exist.
"""

POLLS = [
    {"question": "What is the capital of Egypt?", "options": ["Alexandria", "Cairo", "Giza"],
     "correct_option_id": 1, "explanation": ""},
    {"question": "Which planet is known as the Red Planet?", "options": ["Venus", "Mars", "Jupiter"],
     "correct_option_id": 1, "explanation": "Iron oxide on its surface makes it look red."},
    {"question": "ما هي أكبر قارة في العالم من حيث المساحة؟", "options": ["أفريقيا", "آسيا", "أوروبا"],
     "correct_option_id": 1, "explanation": ""},
    {"question": "In Python, which keyword defines a function?", "options": ["func", "def", "lambda", "define"],
     "correct_option_id": 1, "explanation": ""},
    {"question": 'Which HTTP status code means "Not Found"?', "options": ["200", "301", "404", "500"],
     "correct_option_id": 2, "explanation": "4xx codes are client errors; 404 means the page does not exist."},
]

MODEL_NAME = "qwen2.5-1.5b-instruct (Q4_K_M)"


class Command(BaseCommand):
    help = "Create or reset the read-only demo account and its sample quiz job."

    def handle(self, *args, **options):
        if not SCRIPT_PATH.exists():
            raise CommandError(f"Sample script not found at {SCRIPT_PATH}.")
        code = SCRIPT_PATH.read_text(encoding="utf-8")
        quiz = TaskType.objects.filter(slug="quiz").first()
        if quiz is None:
            raise CommandError("The quiz task type is missing. Run migrate first.")

        with transaction.atomic():
            user = self._reset_user()
            self._build(user, quiz, code)
        self.stdout.write(f"Demo account ready: {settings.DEMO_EMAIL}")

    def _reset_user(self):
        User = get_user_model()
        user, _ = User.objects.get_or_create(email=settings.DEMO_EMAIL)
        user.is_demo = True
        user.is_staff = user.is_superuser = False
        user.username = "Demo"
        user.set_password(settings.DEMO_PASSWORD)
        user.save()
        # Jobs first: a job's script is protected from deletion.
        user.jobs.all().delete()
        user.scripts.all().delete()
        user.workers.all().delete()
        user.destinations.all().delete()
        return user

    def _build(self, user, quiz, code):
        now = timezone.now()
        # Nobody knows this token, so the demo PC can never connect.
        worker = Worker.objects.create(
            user=user, name="Demo PC", os=Worker.OS.WINDOWS, app_version="0.1.0",
            token_hash=hash_token(Worker.new_token()), status=Worker.Status.OFFLINE,
            last_seen_at=now - timedelta(minutes=5),
        )
        model = LocalModel.objects.create(worker=worker, name=MODEL_NAME, runtime="llama.cpp")
        script = Script.upload(user, quiz, code, notes="Sample script from examples/")

        content = QUESTIONS.encode()
        job = Job.objects.create(
            user=user, task_type=quiz, script=script, worker=worker, local_model=model,
            status=Job.Status.SUCCEEDED, params={"question_count": len(POLLS)},
        )
        Attachment.objects.create(
            job=job, kind=Attachment.Kind.QUIZ_SOURCE, content=content, original_name="sample-questions.txt",
            size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(),
        )
        job.log(f"Queued with {len(POLLS)} questions. Waiting for your PC worker.")
        job.log(f"Started on {worker.name}.")
        for number in range(1, len(POLLS) + 1):
            job.log(f"Question {number} of {len(POLLS)}", progress_pct=(number - 1) * 100 // len(POLLS))
        job.log(f"Done: {len(POLLS)} polls ready.", progress_pct=100)
        Result.objects.create(job=job, output=clean_polls(POLLS))
        # Times as a real run would have them: queued, then about two
        # minutes on the PC, finished a few minutes ago.
        queued, started, finished = (now - timedelta(minutes=m) for m in (12, 11, 9))
        Job.objects.filter(pk=job.pk).update(queued_at=queued, started_at=started, finished_at=finished)
        events = list(job.events.order_by("created_at"))
        step = (finished - started) / (len(events) - 2)
        for index, event in enumerate(events):
            at = queued if index == 0 else started + step * (index - 1)
            JobEvent.objects.filter(pk=event.pk).update(created_at=at)
