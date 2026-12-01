"""
Sends a job's polls to its Telegram destinations, each one as soon as the
PC has made it (D-22, amended 2026-11-30). A job sent to a bot with /quiz
goes back to the chat that sent it, with a short note if it fails (D-27).

v1 has no task queue (D-15), so each delivery runs in a background thread
of the server process. Telegram limits how fast a bot may post (about one
message a second in a private chat, 20 a minute in a group), so we wait
between polls and obey "retry after" answers. sent_count is saved after
every poll, so a retry carries on where a failed run stopped.

While the job runs, a delivery goes back and forth between "sending" (a
thread is posting the polls that are ready) and "pending" (all ready polls
are out; waiting for the next). Only one thread sends for a delivery at a
time: a thread must first "claim" the delivery by moving it from pending to
sending, and it checks for new polls, under a row lock, before letting go.
"""

import threading
import time

from django.conf import settings
from django.db import close_old_connections, transaction
from django.db.models import F
from django.utils import timezone

from jobs.models import Job, Result

from . import telegram
from .models import Delivery

PRIVATE_DELAY = 1.1  # seconds between polls in a private chat
GROUP_DELAY = 3.1  # groups and channels: 20 messages a minute
MAX_RETRY_AFTER = 60
MAX_RATE_LIMIT_RETRIES = 3

# When each delivery last posted, so a new thread for the next poll still
# keeps Telegram's pace. One server process in v1 (D-14), so memory is enough.
_last_sent: dict = {}


def start_deliveries(job):
    """After the current transaction commits, send whatever this job has ready."""
    ids = list(
        job.deliveries.filter(status__in=[Delivery.Status.PENDING, Delivery.Status.SENDING])
        .values_list("id", flat=True)
    )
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


def _ready_polls(job_id) -> list:
    return Result.objects.filter(job_id=job_id).values_list("output", flat=True).first() or []


def deliver(delivery_id):
    # Claim it. If another thread is already sending, that one will also
    # pick up the newest polls, so there is nothing to do here.
    claimed = Delivery.objects.filter(pk=delivery_id, status=Delivery.Status.PENDING).update(
        status=Delivery.Status.SENDING
    )
    if not claimed:
        return
    delivery = Delivery.objects.select_related("destination", "job").get(pk=delivery_id)
    destination, job = delivery.destination, delivery.job
    if delivery.attempts == 0:  # the first run; a retry counts itself
        Delivery.objects.filter(pk=delivery_id).update(attempts=F("attempts") + 1)
    # A Telegram job goes back to the chat that sent it (D-27).
    chat_id = job.reply_chat_id or destination.config.get("chat_id")
    delay = PRIVATE_DELAY if is_private(chat_id) else GROUP_DELAY

    try:
        token = destination.get_secret()
        while True:
            polls = _ready_polls(job.id)
            for index in range(delivery.sent_count, len(polls)):
                _keep_pace(delivery_id, delay)
                _send_with_rate_limit(token, chat_id, polls[index])
                _last_sent[delivery_id] = time.monotonic()
                delivery.sent_count = index + 1
                delivery.save(update_fields=["sent_count"])
            outcome = _finish_or_wait(delivery_id, job, destination.label)
            if outcome:
                break
    except (telegram.TelegramError, ValueError) as err:
        delivery.status = Delivery.Status.FAILED
        delivery.response_code = getattr(err, "code", None)
        delivery.last_error = str(err)[:1000]
        delivery.save(update_fields=["status", "response_code", "last_error"])
        job.log(f"Telegram ({destination.label}): stopped after {delivery.sent_count} polls. {err}", level="error")
        return
    if outcome == Delivery.Status.FAILED and job.reply_chat_id:
        _tell_sender_job_stopped(token, chat_id, job.id, delay)


def is_private(chat_id) -> bool:
    # Telegram gives people positive ids, groups and channels negative ones.
    return int(chat_id or 0) > 0


def _tell_sender_job_stopped(token, chat_id, job_id, delay):
    """Whoever sent a Telegram job hears why the polls stopped."""
    job = Job.objects.get(pk=job_id)
    if job.status == Job.Status.FAILED:
        reason = (job.error_message.strip().splitlines() or ["unknown error"])[0][:300]
        text = f"Sorry, this quiz failed: {reason}"
    elif job.status == Job.Status.CANCELLED:
        text = "This quiz was cancelled by the bot's owner."
    else:
        return
    try:
        time.sleep(delay)  # a poll may have just gone out
        telegram.send_message(token, chat_id, text)
    except telegram.TelegramError as err:
        job.log(f"Could not tell the Telegram chat the job stopped. {err}", level="warning")


def _finish_or_wait(delivery_id, job, label) -> str | None:
    """
    All ready polls are out. Under a lock, decide: more arrived (keep going,
    returns None), the job still runs (wait: "pending"), or it ended
    ("sent" or "failed").
    """
    with transaction.atomic():
        delivery = Delivery.objects.select_for_update().get(pk=delivery_id)
        status = Job.objects.values_list("status", flat=True).get(pk=job.id)
        sent = delivery.sent_count
        if len(_ready_polls(job.id)) > sent:
            return None
        if status in Job.OPEN_STATUSES:
            delivery.status = Delivery.Status.PENDING  # the next poll starts us again
            delivery.save(update_fields=["status"])
            return delivery.status
        if status == Job.Status.SUCCEEDED:
            delivery.status = Delivery.Status.SENT
            delivery.sent_at = timezone.now()
            delivery.last_error = ""
            delivery.response_code = 200
            delivery.save(update_fields=["status", "sent_at", "last_error", "response_code"])
        else:
            delivery.status = Delivery.Status.FAILED
            delivery.last_error = f"The job {status} after {sent} poll{'' if sent == 1 else 's'} went out."
            delivery.save(update_fields=["status", "last_error"])
    _last_sent.pop(delivery_id, None)
    if status == Job.Status.SUCCEEDED:
        job.log(f"Sent {sent} poll{'' if sent == 1 else 's'} to {label} on Telegram.")
    return delivery.status


def _keep_pace(delivery_id, delay):
    last = _last_sent.get(delivery_id)
    if last is not None:
        wait = delay - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)


def _send_with_rate_limit(token, chat_id, poll):
    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        try:
            return telegram.send_quiz(token, chat_id, poll)
        except telegram.TelegramError as err:
            if err.code != 429 or attempt == MAX_RATE_LIMIT_RETRIES:
                raise
            time.sleep(min(err.retry_after or 5, MAX_RETRY_AFTER))
