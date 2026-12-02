"""
Idempotent job creation for POST /api/v1/jobs/ (D-30).

The problem: a client sends "create a job", the network drops before the
answer arrives, and the client retries. Without protection that makes two
jobs, and the user's PC does the work twice.

The fix: the client sends a header it makes up once per logical request,

    Idempotency-Key: 9f1c2e7a-...

and sends the same value on every retry. The server remembers which job
that key created and answers a retry with the same job instead of a new one.

How it stays correct when two retries arrive at the same moment: the job
and its IdempotencyKey row are written in one transaction, and the row has
a unique constraint on (user, key). PostgreSQL makes the second insert wait
for the first transaction; once that commits, the second gets an
IntegrityError, rolls back its own job, and replays the first job instead.
So exactly one job exists, without a lock held around the whole request.

If the request fails validation, nothing is saved, so the client can fix
the request and retry with the same key.
"""

import hashlib
import json

from django.db import IntegrityError, transaction

from .models import IDEMPOTENCY_KEY_MAX_LENGTH, IdempotencyKey

HEADER = "Idempotency-Key"


class IdempotencyError(Exception):
    """The key is unusable; the message is safe to show the client."""

    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


def read_key(request) -> str | None:
    key = request.headers.get(HEADER)
    if key is None:
        return None
    key = key.strip()
    if not key or len(key) > IDEMPOTENCY_KEY_MAX_LENGTH:
        raise IdempotencyError(f"{HEADER} must be 1 to {IDEMPOTENCY_KEY_MAX_LENGTH} characters.", 400)
    return key


def request_fingerprint(request) -> str:
    """A hash of what the request asks for: its fields and any file's bytes."""
    parts = {}
    for name in sorted(request.data.keys()):
        values = request.data.getlist(name) if hasattr(request.data, "getlist") else [request.data[name]]
        parts[name] = [_value_fingerprint(v) for v in (values if isinstance(values, list) else [values])]
    for name in sorted(request.FILES.keys()):
        upload = request.FILES[name]
        digest = hashlib.sha256()
        for chunk in upload.chunks():
            digest.update(chunk)
        upload.seek(0)  # the serializer reads it again
        parts[name] = ["file:" + digest.hexdigest()]
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def _value_fingerprint(value):
    if hasattr(value, "chunks"):  # an uploaded file; hashed separately above
        return "file"
    return value


def find_replay(user, key: str, fingerprint: str):
    """The job an earlier request with this key made, or None if the key is new."""
    existing = IdempotencyKey.objects.select_related("job").filter(user=user, key=key).first()
    if existing is None:
        return None
    if existing.is_expired:
        existing.delete()  # forgotten after 24 hours; the key is free again
        return None
    if existing.request_hash != fingerprint:
        raise IdempotencyError(
            f"This {HEADER} was already used for a different request. Use a new key for a new job.", 422
        )
    return existing.job


def create_once(user, key: str, fingerprint: str, create_job):
    """
    Run create_job() and remember its job under the key, in one transaction.
    Returns (job, created). created is False when another request with the
    same key won the race; then the job is that request's job.
    """
    try:
        with transaction.atomic():
            job = create_job()
            IdempotencyKey.objects.create(user=user, key=key, request_hash=fingerprint, job=job)
        return job, True
    except IntegrityError:
        # Another request with this key committed first. Our job was rolled
        # back with the transaction, so only theirs exists.
        job = find_replay(user, key, fingerprint)
        if job is None:  # cannot normally happen; let the client retry
            raise IdempotencyError("A request with this key is still being processed. Retry shortly.", 409)
        return job, False
