from datetime import timedelta

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from api.models import ApiKey, IdempotencyKey
from api.tasks import delete_expired_idempotency_keys
from config.celery import app as celery_app
from destinations import sender
from destinations.models import Delivery, Destination
from destinations.tasks import reap_stuck_deliveries
from jobs import dispatch, maintenance
from jobs.models import Attachment, Job, JobEvent, Result, TaskType
from workers.models import Worker

User = get_user_model()


@pytest.fixture
def user():
    return User.objects.create_user(email="ana@example.com", password="x")


@pytest.fixture
def worker(user):
    return Worker.objects.create(
        user=user, name="pc", os="windows", app_version="0.1", token_hash="t" * 64,
        status=Worker.Status.ONLINE, last_seen_at=timezone.now(),
    )


@pytest.fixture
def cancelled(monkeypatch):
    """Records which jobs the reaper told the PC to stop."""
    calls = []
    monkeypatch.setattr(dispatch, "notify_job_cancelled", lambda job: calls.append(job.id))
    return calls


def running_job(user, worker, started_ago=timedelta(minutes=1), params=None):
    job = Job.objects.create(
        user=user, task_type=TaskType.objects.get(slug="quiz"), status=Job.Status.RUNNING, worker=worker,
        started_at=timezone.now() - started_ago, params=params or {},
    )
    return job


def age_events(job, ago):
    JobEvent.objects.filter(job=job).update(created_at=timezone.now() - ago)


def silence(worker, ago=timedelta(minutes=6)):
    Worker.objects.filter(pk=worker.pk).update(last_seen_at=timezone.now() - ago)


@pytest.mark.django_db
class TestStuckJobReaper:
    def test_a_slow_healthy_job_is_left_alone(self, user, worker):
        job = running_job(user, worker, started_ago=timedelta(hours=5))
        job.log("Question 40 of 50")
        age_events(job, timedelta(minutes=10))

        assert maintenance.reap_stuck_jobs() == {"requeued": 0, "failed": 0}
        job.refresh_from_db()
        assert job.status == Job.Status.RUNNING

    def test_silent_worker_with_nothing_sent_is_queued_again(self, user, worker, django_capture_on_commit_callbacks):
        job = running_job(user, worker)
        silence(worker)

        with django_capture_on_commit_callbacks(execute=True):
            assert maintenance.reap_stuck_jobs() == {"requeued": 1, "failed": 0}
        job.refresh_from_db()
        assert job.status == Job.Status.QUEUED
        assert job.worker is None and job.started_at is None
        assert job.params["requeued"] == 1
        assert "Queued again" in job.events.last().message

    def test_requeued_only_once(self, user, worker, cancelled):
        job = running_job(user, worker, params={"requeued": 1})
        silence(worker)

        assert maintenance.reap_stuck_jobs() == {"requeued": 0, "failed": 1}
        job.refresh_from_db()
        assert job.status == Job.Status.FAILED
        assert "stopped answering" in job.error_message

    def test_silent_worker_after_polls_went_out_fails(self, user, worker, cancelled):
        job = running_job(user, worker)
        Result.objects.create(job=job, output=[{"question": "sent already"}])
        silence(worker)

        assert maintenance.reap_stuck_jobs()["failed"] == 1
        job.refresh_from_db()
        assert job.status == Job.Status.FAILED  # never run twice: polls would repeat

    def test_worker_marked_offline_counts_as_silent(self, user, worker):
        job = running_job(user, worker)
        Worker.objects.filter(pk=worker.pk).update(status=Worker.Status.OFFLINE)

        assert maintenance.reap_stuck_jobs()["requeued"] == 1

    def test_alive_worker_but_no_progress_fails_and_stops_the_pc(
        self, user, worker, cancelled, django_capture_on_commit_callbacks
    ):
        job = running_job(user, worker, started_ago=timedelta(hours=2))
        job.log("Started")
        age_events(job, timedelta(minutes=61))

        with django_capture_on_commit_callbacks(execute=True):
            assert maintenance.reap_stuck_jobs() == {"requeued": 0, "failed": 1}
        job.refresh_from_db()
        assert job.status == Job.Status.FAILED
        assert "No progress" in job.error_message
        assert cancelled == [job.id]

    def test_other_states_are_ignored(self, user, worker):
        for status in [Job.Status.QUEUED, Job.Status.SUCCEEDED]:
            Job.objects.create(user=user, task_type=TaskType.objects.get(slug="quiz"), status=status)
        silence(worker)
        assert maintenance.reap_stuck_jobs() == {"requeued": 0, "failed": 0}


@pytest.mark.django_db
def test_old_attachments_of_finished_jobs_are_deleted(user):
    quiz = TaskType.objects.get(slug="quiz")
    long_ago = timezone.now() - timedelta(days=31)

    def job_with_input(status, finished_at):
        job = Job.objects.create(user=user, task_type=quiz, status=status, finished_at=finished_at)
        Attachment.objects.create(job=job, kind="quiz_source", content=b"Q?", original_name="q.txt", size_bytes=2, sha256="x")
        return job

    old = job_with_input(Job.Status.SUCCEEDED, long_ago)
    recent = job_with_input(Job.Status.FAILED, timezone.now() - timedelta(days=2))
    still_open = job_with_input(Job.Status.QUEUED, None)

    assert maintenance.delete_old_attachments() == 1
    assert not old.attachments.exists()
    assert recent.attachments.exists() and still_open.attachments.exists()
    assert Job.objects.filter(pk=old.pk).exists()  # the job and its history stay


@pytest.mark.django_db
def test_stuck_deliveries_are_freed_and_queued_again(user, monkeypatch):
    queued = []
    monkeypatch.setattr(sender, "enqueue", queued.append)
    destination = Destination.objects.create(user=user, kind="telegram", label="bot", is_active=True)

    def delivery(status, active_ago):
        job = Job.objects.create(user=user, task_type=TaskType.objects.get(slug="quiz"))
        return Delivery.objects.create(
            job=job, destination=destination, status=status, last_activity_at=timezone.now() - active_ago
        )

    stuck = delivery(Delivery.Status.SENDING, timedelta(minutes=30))
    busy = delivery(Delivery.Status.SENDING, timedelta(seconds=5))
    waiting = delivery(Delivery.Status.PENDING, timedelta(hours=1))

    assert reap_stuck_deliveries() == [str(stuck.id)]
    assert queued == [stuck.id]
    stuck.refresh_from_db()
    busy.refresh_from_db()
    waiting.refresh_from_db()
    assert (stuck.status, busy.status, waiting.status) == ("pending", "sending", "pending")


@pytest.mark.django_db
def test_expired_idempotency_keys_are_deleted(user):
    job = Job.objects.create(user=user, task_type=TaskType.objects.get(slug="quiz"))
    ApiKey.issue(user, "k")
    old = IdempotencyKey.objects.create(user=user, key="old", request_hash="h", job=job)
    IdempotencyKey.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(hours=25))
    IdempotencyKey.objects.create(user=user, key="new", request_hash="h", job=job)

    assert delete_expired_idempotency_keys() == 1
    assert list(IdempotencyKey.objects.values_list("key", flat=True)) == ["new"]


def test_every_scheduled_task_exists():
    celery_app.loader.import_default_modules()
    for entry in settings.CELERY_BEAT_SCHEDULE.values():
        assert entry["task"] in celery_app.tasks, entry["task"]
