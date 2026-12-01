"""
Task types, user scripts and jobs (Roadmap M3, Architecture tab).

A TaskType is a kind of work the platform offers, like "quiz". For a quiz
the user uploads their own Python Script (D-11), then submits a Job with
the questions as input. The job waits as "queued" until the user's PC
worker picks it up (M3b). JobEvent rows are the progress lines the
website shows.
"""

import hashlib
import uuid

from django.conf import settings
from django.db import models, transaction


class TaskType(models.Model):
    """Seeded by a data migration, not created by users."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(unique=True)  # "quiz"; "chat_summary" arrives in M4
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    input_schema = models.JSONField(default=dict, blank=True)
    requires_script = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Script(models.Model):
    """
    A Python file the user wrote for a task type. Every upload is a new
    version; only one version per task type is active, and new jobs use it.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="scripts")
    task_type = models.ForeignKey(TaskType, on_delete=models.PROTECT, related_name="scripts")
    version = models.PositiveIntegerField()
    code = models.TextField()
    sha256 = models.CharField(max_length=64)
    notes = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["user", "task_type", "version"], name="unique_script_version"),
            # The database itself refuses two active versions.
            models.UniqueConstraint(
                fields=["user", "task_type"],
                condition=models.Q(is_active=True),
                name="one_active_script",
            ),
        ]

    @classmethod
    def upload(cls, user, task_type, code: str, notes: str = ""):
        """Save a new version and make it the active one."""
        with transaction.atomic():
            # Lock this user's rows so two uploads at once can't take the same number.
            existing = cls.objects.select_for_update().filter(user=user, task_type=task_type)
            last = existing.order_by("-version").values_list("version", flat=True).first() or 0
            existing.filter(is_active=True).update(is_active=False)
            return cls.objects.create(
                user=user,
                task_type=task_type,
                version=last + 1,
                code=code,
                sha256=hashlib.sha256(code.encode()).hexdigest(),
                notes=notes,
                is_active=True,
            )

    def activate(self):
        """Switch back to this version, for example after a bad upload."""
        with transaction.atomic():
            Script.objects.filter(user=self.user, task_type=self.task_type, is_active=True).update(is_active=False)
            self.is_active = True
            self.save(update_fields=["is_active"])

    def __str__(self):
        return f"{self.task_type.slug} v{self.version} ({self.user})"


class Job(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"
        CANCELLED = "cancelled"

    class Source(models.TextChoices):
        WEB = "web"
        API = "api"  # developer API, M5
        TELEGRAM = "telegram"  # sent to the user's bot with /quiz (D-27)

    # A job in one of these states is still waiting or working.
    OPEN_STATUSES = [Status.QUEUED, Status.RUNNING]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="jobs")
    task_type = models.ForeignKey(TaskType, on_delete=models.PROTECT, related_name="jobs")
    # PROTECT: a script that ran a job can't be deleted, so history stays true.
    script = models.ForeignKey(Script, on_delete=models.PROTECT, null=True, blank=True, related_name="jobs")
    worker = models.ForeignKey(
        "workers.Worker", on_delete=models.SET_NULL, null=True, blank=True, related_name="jobs"
    )
    local_model = models.ForeignKey(
        "workers.LocalModel", on_delete=models.SET_NULL, null=True, blank=True, related_name="jobs"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.WEB)
    # Telegram jobs: the chat that sent it, where the polls go back (D-27).
    reply_chat_id = models.BigIntegerField(null=True, blank=True)
    goal_text = models.TextField(blank=True)  # free-text goal, used by chat summaries (M4)
    params = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)
    queued_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "status"])]

    def log(self, message: str, level: str = "info", progress_pct: int | None = None):
        return self.events.create(message=message, level=level, progress_pct=progress_pct)

    def __str__(self):
        return f"{self.task_type.slug} job {self.id} ({self.status})"


def attachment_path(instance, filename):
    # Only migration 0001 uses this (files used to live on disk). Kept so
    # old migrations still load.
    return f"jobs/{instance.job_id}/{uuid.uuid4().hex}.txt"


class Attachment(models.Model):
    """An input file for a job. Pasted text is saved as a file too.

    The bytes live in the database, not on disk: the free server's disk is
    wiped on every restart (D-23). Inputs are capped at 1 MB (inputs.py).
    """

    class Kind(models.TextChoices):
        QUIZ_SOURCE = "quiz_source"
        CHAT_EXPORT = "chat_export"  # M4

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="attachments")
    content = models.BinaryField()
    kind = models.CharField(max_length=20, choices=Kind.choices)
    original_name = models.CharField(max_length=255)
    size_bytes = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    def text(self) -> str:
        return bytes(self.content).decode("utf-8")

    def __str__(self):
        return self.original_name


class JobEvent(models.Model):
    class Level(models.TextChoices):
        INFO = "info"
        WARNING = "warning"
        ERROR = "error"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="events")
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.INFO)
    message = models.CharField(max_length=500)
    progress_pct = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return self.message


class Result(models.Model):
    """What a finished job produced. For a quiz: the list of polls."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.OneToOneField(Job, on_delete=models.CASCADE, related_name="result")
    output = models.JSONField()
    output_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Result of {self.job_id}"
