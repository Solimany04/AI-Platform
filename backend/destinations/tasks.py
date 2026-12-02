"""
Celery tasks for sending results (D-31). The sending logic itself lives in
sender.py; this file only adds the queue's retry rules around it.

Retries: when Telegram cannot be reached, deliver() puts the delivery back
to "pending" and raises TransientDeliveryError. autoretry_for turns that
into a retry with exponential backoff (about 10 s, 20 s, 40 s ... capped at
5 minutes, with random jitter so many deliveries do not all retry at the
same second). The last attempt records the failure instead, so the user
sees it and can retry from the website.
"""

from datetime import timedelta

from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from . import sender
from .models import Delivery

MAX_RETRIES = 6


@shared_task(
    bind=True,
    autoretry_for=(sender.TransientDeliveryError,),
    retry_backoff=10,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=MAX_RETRIES,
    acks_late=True,
    # A long quiz in a group chat is slow on purpose (3 s a poll). The soft
    # limit raises inside the task; the hard limit kills a stuck worker.
    soft_time_limit=15 * 60,
    time_limit=16 * 60,
)
def deliver_task(self, delivery_id: str):
    sender.deliver(delivery_id, final_attempt=self.request.retries >= MAX_RETRIES)


# How long a delivery may stay "sending" without sending anything. Longer
# than the task's hard time limit, so a live task is never interrupted.
SENDING_SILENCE = timedelta(minutes=20)


@shared_task
def reap_stuck_deliveries():
    """
    A delivery stays "sending" while a task holds it. If that task's worker
    died (a crash, a container restart), Celery hands the message to another
    worker (acks_late), but that worker cannot claim a delivery that still
    says "sending". This frees such deliveries and queues them again; the
    retry resumes at sent_count, so no poll is sent twice (D-32).
    """
    cutoff = timezone.now() - SENDING_SILENCE
    stuck = Delivery.objects.filter(status=Delivery.Status.SENDING).filter(
        Q(last_activity_at__lt=cutoff) | Q(last_activity_at__isnull=True, created_at__lt=cutoff)
    )
    freed = []
    for delivery_id in stuck.values_list("id", flat=True):
        # Only if it is still stuck: a live task may have moved it meanwhile.
        if Delivery.objects.filter(pk=delivery_id, status=Delivery.Status.SENDING).update(
            status=Delivery.Status.PENDING
        ):
            sender.enqueue(delivery_id)
            freed.append(str(delivery_id))
    return freed
