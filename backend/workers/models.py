"""
Pairing a PC worker to a user (Roadmap M2, D-12).

1. On the website the user asks for a PairingCode: short, one-time,
   valid for 10 minutes.
2. They type it into the worker CLI, which sends it to /api/workers/pair/.
3. The server creates a Worker and returns a long secret token, once.
   Only a hash of the token is stored, like a password.
"""

import hashlib
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

# No 0/O, 1/I/L: easy to read off a screen and type.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
CODE_LIFETIME = timedelta(minutes=10)
# A worker sends a heartbeat every 30 seconds. If we have not heard from
# it for this long, treat it as offline even if the socket never said
# goodbye (for example after a server restart or a dropped network).
ONLINE_GRACE = timedelta(seconds=90)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_code(raw: str) -> str:
    """'k7mq-2xpa' and 'K7MQ2XPA' are the same code."""
    return raw.replace("-", "").replace(" ", "").upper()


class PairingCode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pairing_codes")
    code = models.CharField(max_length=CODE_LENGTH, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @classmethod
    def issue(cls, user):
        """Create a fresh code for this user, retrying on the rare clash."""
        while True:
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            if not cls.objects.filter(code=code).exists():
                return cls.objects.create(user=user, code=code, expires_at=timezone.now() + CODE_LIFETIME)

    @property
    def display_code(self) -> str:
        return f"{self.code[:4]}-{self.code[4:]}"

    def is_usable(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()

    def __str__(self):
        return self.display_code


class Worker(models.Model):
    class Status(models.TextChoices):
        ONLINE = "online"
        OFFLINE = "offline"
        REVOKED = "revoked"

    class OS(models.TextChoices):
        WINDOWS = "windows"
        MACOS = "macos"
        LINUX = "linux"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="workers")
    pairing_code = models.OneToOneField(
        PairingCode, on_delete=models.SET_NULL, null=True, blank=True, related_name="worker"
    )
    name = models.CharField(max_length=100)
    os = models.CharField(max_length=10, choices=OS.choices)
    app_version = models.CharField(max_length=20)
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OFFLINE)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def live_status(self) -> str:
        """Status as the website should show it right now."""
        if self.status == self.Status.ONLINE and (
            self.last_seen_at is None or timezone.now() - self.last_seen_at > ONLINE_GRACE
        ):
            return self.Status.OFFLINE
        return self.status

    @staticmethod
    def new_token() -> str:
        return secrets.token_urlsafe(32)

    def __str__(self):
        return f"{self.name} ({self.user})"


class LocalModel(models.Model):
    """A local model a worker reports it can run (Architecture tab, D-13)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    worker = models.ForeignKey(Worker, on_delete=models.CASCADE, related_name="local_models")
    name = models.CharField(max_length=200)  # for example "qwen2.5-1.5b-instruct (Q4_K_M)"
    runtime = models.CharField(max_length=50)  # "llama.cpp" in v1; Ollama after v1
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["worker", "name"], name="unique_model_per_worker")]
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} on {self.worker.name}"
