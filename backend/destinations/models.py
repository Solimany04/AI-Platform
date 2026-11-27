"""
Where results go (D-06, D-16, D-22). In v1: Telegram, through the user's
own bot. Webhooks arrive in M5. The website itself is not a Destination:
every result shows there anyway.
"""

import uuid

from django.conf import settings
from django.db import models

from . import crypto


class Destination(models.Model):
    class Kind(models.TextChoices):
        TELEGRAM = "telegram"
        WEBHOOK = "webhook"  # M5

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="destinations")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    label = models.CharField(max_length=100)
    # Telegram: {"bot_username", "bot_name", "chat_id", "chat_type", "chat_title"}
    config = models.JSONField(default=dict, blank=True)
    secret_encrypted = models.TextField(blank=True)  # the bot token, encrypted
    is_active = models.BooleanField(default=False)  # true once a chat is chosen
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def set_secret(self, value: str):
        self.secret_encrypted = crypto.encrypt(value)

    def get_secret(self) -> str:
        return crypto.decrypt(self.secret_encrypted)

    def __str__(self):
        return f"{self.label} ({self.kind})"


class Delivery(models.Model):
    """One job's result going to one destination."""

    class Status(models.TextChoices):
        PENDING = "pending"  # waiting for the job to finish
        SENDING = "sending"
        SENT = "sent"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey("jobs.Job", on_delete=models.CASCADE, related_name="deliveries")
    destination = models.ForeignKey(Destination, on_delete=models.CASCADE, related_name="deliveries")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    # How many polls already went out, so a retry carries on from there
    # instead of sending duplicates.
    sent_count = models.PositiveIntegerField(default=0)
    response_code = models.PositiveIntegerField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.UniqueConstraint(fields=["job", "destination"], name="one_delivery_per_destination")]

    def __str__(self):
        return f"{self.job_id} -> {self.destination} ({self.status})"
