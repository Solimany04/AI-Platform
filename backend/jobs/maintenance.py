"""
Scheduled clean-up, run by Celery beat (D-32). Plain functions, so tests
call them directly; jobs/tasks.py only schedules them.

The stuck-job reaper
--------------------
A job is "running" from the moment a PC worker claims it until the worker
reports a result or an error. When the worker's WebSocket closes cleanly,
the consumer fails its running jobs at once (dispatch.fail_running_jobs).
Two cases slip past that, and the reaper catches them:

1. The worker went silent without a clean close: the server restarted,
   the PC lost power, or the network dropped. The worker sends a heartbeat
   every 30 seconds (Worker.last_seen_at), so a worker silent for
   WORKER_SILENCE is gone.
2. The worker is alive but the job makes no progress: the user's script is
   stuck. Scripts log progress and polls as they go, so no event for
   NO_PROGRESS means it hangs.

How it avoids killing a slow but healthy job: it never looks at how long a
job has run. A job may run for hours as long as its worker keeps sending
heartbeats and the job keeps logging events.

What happens to a reaped job: if nothing was sent yet (no polls, no
result) it goes back to the queue once, so the PC can run it again when it
returns. Otherwise it fails with a clear message, because polls already on
Telegram must not be sent twice.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from workers.models import Worker

from . import dispatch
from .models import Attachment, Job, Result

WORKER_SILENCE = timedelta(minutes=5)  # 10 missed heartbeats
NO_PROGRESS = timedelta(minutes=60)
MAX_REQUEUES = 1
ATTACHMENT_RETENTION = timedelta(days=30)

FINISHED_STATUSES = [Job.Status.SUCCEEDED, Job.Status.FAILED, Job.Status.CANCELLED]


def _worker_is_silent(worker, now) -> bool:
    return (
        worker is None
        or worker.status != Worker.Status.ONLINE
        or worker.last_seen_at is None
        or worker.last_seen_at < now - WORKER_SILENCE
    )


def _last_activity(job):
    last_event = job.events.order_by("-created_at").values_list("created_at", flat=True).first()
    return max(filter(None, [last_event, job.started_at]), default=None)


def reap_stuck_jobs(now=None) -> dict:
    now = now or timezone.now()
    counts = {"requeued": 0, "failed": 0}
    for job in Job.objects.filter(status=Job.Status.RUNNING).select_related("worker"):
        worker_silent = _worker_is_silent(job.worker, now)
        if worker_silent:
            reason = "Your PC worker stopped answering while running this job."
        else:
            last = _last_activity(job)
            if last is not None and last >= now - NO_PROGRESS:
                continue  # healthy: the worker is alive and the job moves
            minutes = int(NO_PROGRESS.total_seconds() // 60)
            reason = f"No progress from your PC for {minutes} minutes, so the job was stopped."

        outcome = _reap(job.pk, reason, worker_silent)
        if outcome:
            counts[outcome] += 1
    return counts


def _reap(job_id, reason, worker_silent) -> str | None:
    with transaction.atomic():
        # Lock and re-read: the worker may have finished the job meanwhile.
        job = Job.objects.select_for_update().filter(pk=job_id, status=Job.Status.RUNNING).first()
        if job is None:
            return None
        nothing_sent = not Result.objects.filter(job=job).exists()
        requeues = job.params.get("requeued", 0)
        old_worker = job.worker

        if worker_silent and nothing_sent and requeues < MAX_REQUEUES:
            job.status = Job.Status.QUEUED
            job.worker = None
            job.local_model = None
            job.started_at = None
            job.params = {**job.params, "requeued": requeues + 1}
            job.save(update_fields=["status", "worker", "local_model", "started_at", "params"])
            job.log(f"{reason} Queued again; it starts when your PC is back.", level="warning")
            user_id = job.user_id
            transaction.on_commit(lambda: dispatch.notify_jobs_available(user_id))
            return "requeued"

        if old_worker is not None:
            transaction.on_commit(lambda: dispatch.notify_job_cancelled(job))  # stop it on the PC
        dispatch.fail_job(job, reason)
        return "failed"


def delete_old_attachments(now=None) -> int:
    """
    Inputs (quiz text, chat exports) of jobs that finished more than
    ATTACHMENT_RETENTION ago. The job, its events and its result stay.
    Keeping user content only as long as a job needs it is part of the
    privacy promise.
    """
    now = now or timezone.now()
    deleted, _ = Attachment.objects.filter(
        job__status__in=FINISHED_STATUSES, job__finished_at__lt=now - ATTACHMENT_RETENTION
    ).delete()
    return deleted
