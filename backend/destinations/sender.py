"""
Sends a finished job's polls to its Telegram destinations.

v1 has no task queue (D-15), so each delivery runs in a background thread
of the server process. Telegram limits how fast a bot may post (about one
message a second in a private chat, 20 a minute in a group), so we wait
between polls and obey "retry after" answers. sent_count is saved after
every poll, so a retry carries on where a failed run stopped.
"""

import threading
import time

from django.conf import settings
from django.db import close_old_connections, transaction
from django.utils import timezone

from . import telegram
from .models import Delivery

PRIVATE_DELAY = 1.1  # seconds between polls in a private chat
GROUP_DELAY = 3.1  # groups and channels: 20 messages a minute
MAX_RETRY_AFTER = 60
MAX_RATE_LIMIT_RETRIES = 3


def start_deliveries(job):
    """Send this job's pending deliveries once the current transaction commits."""
    ids = list(job.deliveries.filter(status=Delivery.Status.PENDING).values_list("id", flat=True))
    for delivery_id in ids:
        transaction.on_commit(lambda delivery_id=delivery_id: run_in_background(delivery_id))


def run_in_background(delivery_id):
    if getattr(settings, "DELIVERY_INLINE", False):  # tests: run now, in this thread
        deliver(delivery_id)
    else:
        threading.Thread(target=_thread_main, args=(delivery_id,), daemon=True).start()


def _thread_main(delivery_id):
    try:
        deliver(delivery_id)
    finally:
        close_old_connections()  # a thread opens its own database connection


def deliver(delivery_id):
    delivery = Delivery.objects.select_related("destination", "job__result").get(pk=delivery_id)
    destination, job = delivery.destination, delivery.job
    polls = job.result.output
    chat_id = destination.config.get("chat_id")
    delay = PRIVATE_DELAY if destination.config.get("chat_type") == "private" else GROUP_DELAY

    delivery.status = Delivery.Status.SENDING
    delivery.attempts += 1
    delivery.save(update_fields=["status", "attempts"])

    try:
        token = destination.get_secret()
        for index in range(delivery.sent_count, len(polls)):
            if index > delivery.sent_count:
                time.sleep(delay)
            _send_with_rate_limit(token, chat_id, polls[index])
            delivery.sent_count = index + 1
            delivery.save(update_fields=["sent_count"])
    except (telegram.TelegramError, ValueError) as err:
        delivery.status = Delivery.Status.FAILED
        delivery.response_code = getattr(err, "code", None)
        delivery.last_error = str(err)[:1000]
        delivery.save(update_fields=["status", "response_code", "last_error"])
        job.log(
            f"Telegram ({destination.label}): stopped after {delivery.sent_count} of {len(polls)} polls. {err}",
            level="error",
        )
        return

    delivery.status = Delivery.Status.SENT
    delivery.sent_at = timezone.now()
    delivery.last_error = ""
    delivery.response_code = 200
    delivery.save(update_fields=["status", "sent_at", "last_error", "response_code"])
    job.log(f"Sent {len(polls)} poll{'' if len(polls) == 1 else 's'} to {destination.label} on Telegram.")


def _send_with_rate_limit(token, chat_id, poll):
    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        try:
            return telegram.send_quiz(token, chat_id, poll)
        except telegram.TelegramError as err:
            if err.code != 429 or attempt == MAX_RATE_LIMIT_RETRIES:
                raise
            time.sleep(min(err.retry_after or 5, MAX_RETRY_AFTER))
