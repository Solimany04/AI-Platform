"""Celery beat tasks for the public API (D-32)."""

from celery import shared_task
from django.utils import timezone

from .models import IDEMPOTENCY_KEY_LIFETIME, IdempotencyKey


@shared_task
def delete_expired_idempotency_keys():
    """Keys older than 24 hours are never replayed again, so drop them."""
    deleted, _ = IdempotencyKey.objects.filter(created_at__lt=timezone.now() - IDEMPOTENCY_KEY_LIFETIME).delete()
    return deleted
