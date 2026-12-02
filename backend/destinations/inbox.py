"""
Messages people send to a user's bot (D-27, D-28). Telegram posts each one
to our webhook and we handle it right there: a job is created and the bot
replies within a second or two. It stays in the request, not in Celery:
the work is a few quick database writes and one reply, and the person in
the chat is waiting for it. Waking the owner's worker goes through the
channel layer (Redis on the PC, D-31; memory without it, D-14).

/start or /help    how to use the bot
/quiz <questions>  a quiz job on the bot owner's PC; polls come back here
a .txt file        the same, with the questions in the file

Anyone who can message the bot may use it; the job runs on the bot owner's
worker with their active quiz script. A limit per chat is for after v1 (Q-06).
"""

import hmac
import logging
import secrets
import time

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from jobs import dispatch
from jobs.inputs import MAX_INPUT_BYTES, InputError, count_questions
from jobs.models import Job, Script, TaskType
from jobs.submit import create_quiz_job
from workers.models import Worker

from . import telegram
from .models import Destination, TelegramChat

log = logging.getLogger(__name__)

HELP_TEXT = (
    "I turn quiz questions into Telegram quiz polls.\n\n"
    "Send /quiz and your questions in one message, or send a .txt file. "
    "Leave a blank line between questions. For example:\n\n"
    "/quiz\n"
    "What is 2 + 2?\n"
    "A) 3\n"
    "B) 4\n"
    "Answer: B\n\n"
    "Capital of Egypt?\n"
    "A) Giza\n"
    "B) Cairo\n"
    "Answer: B"
)
NO_QUESTIONS_TEXT = "Send your questions after /quiz in the same message, or send a .txt file. /help shows an example."
NOT_TXT_TEXT = "Send the questions as a .txt file (UTF-8 text)."
NO_SCRIPT_TEXT = "This bot can't make quizzes yet: its owner has not uploaded a quiz script."
GOT_IT_TEXT = "Got it, {count} question{plural}. Working on it."
QUEUED_TEXT = "Queued. No worker connected; it will run when the PC is back."


# Webhooks -------------------------------------------------------------------


def webhook_url(destination) -> str:
    return f"{settings.TELEGRAM_WEBHOOK_URL}/api/telegram/webhook/{destination.id}/"


def register_webhook(destination):
    """Point the bot's webhook at this server. Needs TELEGRAM_WEBHOOK_URL."""
    secret = destination.config.get("webhook_secret")
    if not secret:
        # Telegram allows 1-256 characters: A-Z, a-z, 0-9, _ and -.
        secret = secrets.token_urlsafe(32)
        destination.config["webhook_secret"] = secret
        destination.save(update_fields=["config"])
    telegram.set_webhook(destination.get_secret(), webhook_url(destination), secret)


# A brand new tunnel address can take a little while to be known worldwide;
# until then Telegram refuses it ("Failed to resolve host"). Try again.
WEBHOOK_TRIES = 8
WEBHOOK_RETRY_SECONDS = 10


def register_all_webhooks(wait=time.sleep, on_retry=None) -> list[tuple[Destination, str | None]]:
    """Register every Telegram bot; return (destination, error or None) for each."""
    results = []
    for destination in Destination.objects.filter(kind=Destination.Kind.TELEGRAM):
        error = None
        for attempt in range(1, WEBHOOK_TRIES + 1):
            try:
                register_webhook(destination)
                error = None
                break
            except ValueError as err:  # the saved token can't be read
                error = str(err)
                break
            except telegram.TelegramError as err:
                error = str(err)
                if err.code == 401 or attempt == WEBHOOK_TRIES:
                    break  # a wrong token never gets better
                if on_retry:
                    on_retry(destination, error)
                wait(WEBHOOK_RETRY_SECONDS)
        results.append((destination, error))
    return results


def secret_matches(destination, given: str) -> bool:
    expected = destination.config.get("webhook_secret", "")
    return bool(expected) and hmac.compare_digest(expected.encode(), (given or "").encode())


def is_new_update(destination_id, update_id) -> bool:
    """
    Telegram sends an update again if we were slow to answer. Remember the
    newest id per bot, so the same /quiz never makes two jobs.
    """
    if not isinstance(update_id, int):
        return True
    with transaction.atomic():
        destination = Destination.objects.select_for_update().get(pk=destination_id)
        if update_id <= destination.config.get("last_update_id", -1):
            return False
        destination.config["last_update_id"] = update_id
        destination.save(update_fields=["config"])
    return True


# Handling one update ----------------------------------------------------------


def handle_update(destination_id, update: dict):
    destination = Destination.objects.get(pk=destination_id)
    for chat in telegram.chats_in(update):
        TelegramChat.objects.update_or_create(
            destination=destination,
            chat_id=chat["id"],
            defaults={"title": chat["title"][:255], "type": chat["type"], "last_seen_at": timezone.now()},
        )
    message = update.get("message")
    if not message or (message.get("from") or {}).get("is_bot"):
        return  # channel posts and membership changes only teach us the chat

    token = destination.get_secret()
    chat = telegram.chat_info(message["chat"])

    def reply(text):
        try:
            telegram.send_message(token, chat["id"], text, reply_to=message.get("message_id"))
        except telegram.TelegramError as err:
            log.warning("Could not reply in Telegram chat %s: %s", chat["id"], err)

    text = message.get("text") or ""
    command = _command(text or message.get("caption") or "", destination)
    document = message.get("document")

    if command in ("/start", "/help"):
        reply(HELP_TEXT)
    elif document and (command in ("/quiz", None)):
        _quiz_from_file(destination, token, chat, message, document, reply)
    elif command == "/quiz":
        _quiz(destination, chat, message, _after_command(text), "telegram.txt", reply)
    elif chat["type"] == "private" and command is None:
        reply(HELP_TEXT)  # in groups, stay quiet about ordinary chatter


def _command(text: str, destination) -> str | None:
    """'/quiz@my_bot rest' -> '/quiz'. None if there is no command for this bot."""
    if not text.startswith("/"):
        return None
    word = text.split(maxsplit=1)[0].lower()
    name, _, bot = word.partition("@")
    if bot and bot != destination.config.get("bot_username", "").lower():
        return None  # a command for another bot in the same group
    return name


def _after_command(text: str) -> str:
    parts = text.split(maxsplit=1)
    return parts[1] if len(parts) > 1 else ""


def _quiz_from_file(destination, token, chat, message, document, reply):
    name = document.get("file_name") or "questions.txt"
    if not name.lower().endswith(".txt"):
        reply(NOT_TXT_TEXT)
        return
    if (document.get("file_size") or 0) > MAX_INPUT_BYTES:
        reply(f"The file is too big (limit {MAX_INPUT_BYTES // 1000} KB).")
        return
    try:
        text = telegram.download_file(token, document["file_id"], MAX_INPUT_BYTES).decode("utf-8-sig")
    except UnicodeDecodeError:
        reply(NOT_TXT_TEXT)
        return
    except telegram.TelegramError as err:
        reply(f"I could not read the file: {err.description}")
        return
    _quiz(destination, chat, message, text, name, reply)


def _quiz(destination, chat, message, text, original_name, reply):
    try:
        count = count_questions(text)
    except InputError as err:
        reply(NO_QUESTIONS_TEXT if not text.strip() else str(err))
        return
    owner = destination.user
    task_type = TaskType.objects.get(slug="quiz")
    script = Script.objects.filter(user=owner, task_type=task_type, is_active=True).first()
    if script is None:
        reply(NO_SCRIPT_TEXT)
        return

    sender = message.get("from") or {}
    job = create_quiz_job(
        user=owner,
        task_type=task_type,
        script=script,
        text=text,
        question_count=count,
        original_name=original_name,
        source=Job.Source.TELEGRAM,
        reply_chat_id=chat["id"],
        destinations=[destination],
        params={
            "reply_chat_title": chat["title"],
            "telegram_from": sender.get("username") or sender.get("first_name") or "",
        },
    )
    dispatch.notify_jobs_available(owner.id)
    online = Worker.objects.filter(user=owner, status=Worker.Status.ONLINE).exists()
    reply(GOT_IT_TEXT.format(count=count, plural="" if count == 1 else "s") if online else QUEUED_TEXT)
    return job
