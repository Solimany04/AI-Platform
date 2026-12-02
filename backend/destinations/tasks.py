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

from celery import shared_task

from . import sender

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
