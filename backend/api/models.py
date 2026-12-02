"""
API keys for the public REST API (v2 Roadmap V2-1, takes over M5; D-29).

A developer makes a key on the website and sends it with every request:

    Authorization: Bearer aip_<43 random characters>

The full key is shown once, when it is made. The database keeps only:
- a SHA-256 hash of the key, to find it when a request comes in, and
- its first 12 characters (the prefix), so the website can show which
  key is which without being able to rebuild it.

Why SHA-256 and not a slow password hash like PBKDF2 or bcrypt: a password
is short and guessable, so a slow hash makes guessing expensive. An API
key is 256 random bits, which nobody can guess even with a fast hash, and a
fast hash lets us look the key up with one indexed query on every request.
The worker tokens follow the same pattern (workers.models.hash_token).

Revoking sets revoked_at instead of deleting the row, so the website can
still show the key and when it was last used.
"""

import hashlib
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

KEY_PREFIX = "aip_"  # makes a leaked key easy to recognise in logs or code
PREFIX_LENGTH = 12  # "aip_" + 8 characters, enough to tell keys apart
MAX_ACTIVE_KEYS = 10
# Writing last_used_at on every request would turn every read into a write.
# Once a minute is precise enough for "last used 5 minutes ago".
LAST_USED_PRECISION = timedelta(minutes=1)


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode()).hexdigest()


class ApiKey(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_keys")
    name = models.CharField(max_length=100)
    prefix = models.CharField(max_length=PREFIX_LENGTH)
    key_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @classmethod
    def issue(cls, user, name: str):
        """Make a key. Returns (ApiKey, raw_key); the raw key is never stored."""
        raw_key = KEY_PREFIX + secrets.token_urlsafe(32)
        api_key = cls.objects.create(
            user=user, name=name, prefix=raw_key[:PREFIX_LENGTH], key_hash=hash_key(raw_key)
        )
        return api_key, raw_key

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    def revoke(self):
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.save(update_fields=["revoked_at"])

    def touch(self):
        """Record use, at most once per LAST_USED_PRECISION."""
        now = timezone.now()
        if self.last_used_at is None or now - self.last_used_at >= LAST_USED_PRECISION:
            # update() skips the model's save() and writes one column.
            ApiKey.objects.filter(pk=self.pk).update(last_used_at=now)
            self.last_used_at = now

    def __str__(self):
        return f"{self.name} ({self.prefix}...)"


# Idempotency ------------------------------------------------------------------

IDEMPOTENCY_KEY_MAX_LENGTH = 255
# How long a client may retry with the same Idempotency-Key. After this the
# key is forgotten and may be used again (Stripe uses the same 24 hours).
IDEMPOTENCY_KEY_LIFETIME = timedelta(hours=24)


class IdempotencyKey(models.Model):
    """
    Remembers which job an Idempotency-Key header created (api.idempotency).

    The unique constraint on (user, key) is what makes retries safe: two
    requests with the same key cannot both insert a row, even at the same
    moment. Keys belong to the user, not to one API key, so rotating API
    keys mid-retry still finds the first job.
    """

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="idempotency_keys")
    key = models.CharField(max_length=IDEMPOTENCY_KEY_MAX_LENGTH)
    # A hash of the request body, to catch the same key reused for a
    # different request, which is a client bug.
    request_hash = models.CharField(max_length=64)
    job = models.ForeignKey("jobs.Job", on_delete=models.CASCADE, related_name="idempotency_keys")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="unique_idempotency_key_per_user")]

    @property
    def is_expired(self) -> bool:
        return timezone.now() - self.created_at > IDEMPOTENCY_KEY_LIFETIME

    def __str__(self):
        return f"{self.key} -> {self.job_id}"
