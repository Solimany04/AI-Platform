"""
Moving jobs between the core and PC workers (D-14). Plain synchronous
functions: the WebSocket consumer calls them through
database_sync_to_async, and tests can call them directly.

1. A free worker asks for work ("job_request").
2. claim_next_job gives it the user's oldest queued job. The row is
   locked while we claim it, so two workers can never take the same job.
3. The worker sends progress, then a result or an error.
"""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Job, Result
from .polls import InvalidOutput, clean_polls

MAX_ERROR = 2000


def user_group(user_id) -> str:
    """Every connected worker of one user listens on this group."""
    return f"user.{user_id}.workers"


def worker_group(worker_id) -> str:
    return f"worker.{worker_id}"


def notify_jobs_available(user_id):
    """Wake the user's idle workers after a new job is queued."""
    async_to_sync(get_channel_layer().group_send)(user_group(user_id), {"type": "jobs.available"})


def notify_job_cancelled(job):
    if job.worker_id:
        async_to_sync(get_channel_layer().group_send)(
            worker_group(job.worker_id), {"type": "job.cancelled", "job_id": str(job.id)}
        )


def claim_next_job(worker) -> dict | None:
    """Give this worker the user's oldest queued job, as the message to send it."""
    with transaction.atomic():
        job = (
            Job.objects.select_for_update(skip_locked=True)
            .filter(user_id=worker.user_id, status=Job.Status.QUEUED)
            .order_by("queued_at")
            .first()
        )
        if job is None:
            return None
        job.status = Job.Status.RUNNING
        job.worker = worker
        job.local_model = worker.local_models.filter(is_available=True).first()
        job.started_at = timezone.now()
        job.save(update_fields=["status", "worker", "local_model", "started_at"])

    job.log(f"Started on {worker.name}.")
    attachment = job.attachments.first()
    with attachment.file.open("rb") as f:
        text = f.read().decode("utf-8")
    return {
        "type": "job",
        "job_id": str(job.id),
        "task_type": job.task_type.slug,
        "script": {"version": job.script.version, "code": job.script.code} if job.script else None,
        "input": text,
        "params": job.params,
    }


def running_job(worker, job_id):
    """The job, if it is still running on this worker; otherwise None."""
    try:
        return Job.objects.get(pk=job_id, worker=worker, status=Job.Status.RUNNING)
    except (Job.DoesNotExist, ValidationError, ValueError, TypeError):
        return None  # unknown id, someone else's job, cancelled, or finished


def record_progress(worker, job_id, message, progress_pct=None) -> bool:
    job = running_job(worker, job_id)
    if job is None:
        return False
    if not isinstance(progress_pct, int) or isinstance(progress_pct, bool):
        progress_pct = None
    else:
        progress_pct = max(0, min(100, progress_pct))
    job.log(str(message)[:500], progress_pct=progress_pct)
    return True


def record_result(worker, job_id, output) -> bool:
    job = running_job(worker, job_id)
    if job is None:
        return False
    try:
        polls = clean_polls(output)
    except InvalidOutput as err:
        _fail(job, f"The script's output was rejected. {err}")
        return True
    with transaction.atomic():
        Result.objects.create(job=job, output=polls)
        job.status = Job.Status.SUCCEEDED
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "finished_at"])
    job.log(f"Done: {len(polls)} poll{'' if len(polls) == 1 else 's'} ready.", progress_pct=100)
    # Imported here: destinations depends on jobs, not the other way round.
    from destinations.sender import start_deliveries

    start_deliveries(job)
    return True


def record_failure(worker, job_id, error) -> bool:
    job = running_job(worker, job_id)
    if job is None:
        return False
    _fail(job, str(error) or "The worker reported an error.")
    return True


def fail_running_jobs(worker, reason: str):
    """Called when a worker disconnects in the middle of a job."""
    for job in Job.objects.filter(worker=worker, status=Job.Status.RUNNING):
        _fail(job, reason)


def _fail(job, message: str):
    message = message[:MAX_ERROR]
    job.status = Job.Status.FAILED
    job.error_message = message
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "error_message", "finished_at"])
    job.log(message.strip().splitlines()[0][:500], level="error")
