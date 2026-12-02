"""
Celery: the background task queue for server-side side effects (D-31).

Why a queue instead of the v1 background threads (D-15): a thread lives in
the server process. If the server restarts while it is posting polls, that
work is lost, nobody retries it, and nothing shows it happened. A Celery
task is a message in Redis: a separate worker process picks it up, retries
it with backoff when Telegram cannot be reached, and with acks_late a task
whose worker dies is handed to another worker.

What never runs here: LLM work. Models run on the user's own PC worker;
that is the product and the privacy promise. Celery only does server-side
chores like sending polls to Telegram and cleaning up old data.

Run a worker with:   celery -A config worker -l info
Run the scheduler:   celery -A config beat -l info
(docker compose starts both.)
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("aiplatform")
# Every setting starting with CELERY_ in settings.py configures Celery.
app.config_from_object("django.conf:settings", namespace="CELERY")
# Finds tasks.py in every installed app.
app.autodiscover_tasks()
