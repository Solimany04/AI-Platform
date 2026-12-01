"""
The few Telegram Bot API calls we need, with plain urllib (no extra
library). The API lives at https://api.telegram.org/bot<token>/<method>.
Tests replace `call` and `fetch` so nothing reaches Telegram.
"""

import json
import urllib.error
import urllib.request

from django.conf import settings


class TelegramError(Exception):
    def __init__(self, description: str, code: int | None = None, retry_after: int | None = None):
        super().__init__(description)
        self.description = description
        self.code = code
        self.retry_after = retry_after


def call(token: str, method: str, payload: dict | None = None, timeout: float = 20) -> dict | list:
    """POST a Bot API method; return its "result" or raise TelegramError."""
    url = f"{settings.TELEGRAM_API_BASE}/bot{token}/{method}"
    request = urllib.request.Request(
        url, data=json.dumps(payload or {}).encode(), headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read())
    except urllib.error.HTTPError as err:
        try:
            body = json.loads(err.read())
        except ValueError:
            raise TelegramError(f"Telegram answered HTTP {err.code}.", code=err.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise TelegramError(f"Cannot reach Telegram ({err}).") from None

    if not body.get("ok"):
        params = body.get("parameters") or {}
        raise TelegramError(
            body.get("description", "Telegram refused the request."),
            code=body.get("error_code"),
            retry_after=params.get("retry_after"),
        )
    return body["result"]


def get_me(token: str) -> dict:
    return call(token, "getMe")


def chat_info(chat: dict) -> dict:
    """The id, type and a readable title of a Telegram chat object."""
    title = chat.get("title") or " ".join(
        part for part in (chat.get("first_name"), chat.get("last_name")) if part
    ) or chat.get("username") or str(chat["id"])
    return {"id": chat["id"], "type": chat.get("type", "private"), "title": title}


# The update kinds the bot listens to, by getUpdates or by webhook.
UPDATE_KINDS = ["message", "channel_post", "my_chat_member"]


def chats_in(update: dict) -> list[dict]:
    return [chat_info(update[key]["chat"]) for key in UPDATE_KINDS if (update.get(key) or {}).get("chat")]


def recent_chats(token: str) -> list[dict]:
    """
    Chats the bot has heard from lately: private chats where someone wrote
    to it, and groups or channels it was added to. Telegram keeps these
    updates for 24 hours. Refused with code 409 while a webhook is set.
    """
    updates = call(token, "getUpdates", {"allowed_updates": UPDATE_KINDS})
    chats = {}
    for update in updates:
        for chat in chats_in(update):
            chats[chat["id"]] = chat
    return list(chats.values())


def set_webhook(token: str, url: str, secret: str) -> dict:
    """Telegram will POST every new update to url, with secret in a header."""
    return call(token, "setWebhook", {"url": url, "secret_token": secret, "allowed_updates": UPDATE_KINDS})


def delete_webhook(token: str) -> dict:
    return call(token, "deleteWebhook")


def download_file(token: str, file_id: str, max_bytes: int) -> bytes:
    """Fetch a file someone sent the bot (getFile, then the file itself)."""
    info = call(token, "getFile", {"file_id": file_id})
    if (info.get("file_size") or 0) > max_bytes:
        raise TelegramError("The file is too big.")
    data = fetch(f"{settings.TELEGRAM_API_BASE}/file/bot{token}/{info['file_path']}", max_bytes + 1)
    if len(data) > max_bytes:
        raise TelegramError("The file is too big.")
    return data


def fetch(url: str, max_bytes: int) -> bytes:
    """GET at most max_bytes. Tests replace this, like `call`."""
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.read(max_bytes)
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise TelegramError(f"Cannot download the file ({err}).") from None


def send_message(token: str, chat_id, text: str, reply_to: int | None = None) -> dict:
    payload = {"chat_id": chat_id, "text": text}
    if reply_to:
        # allow_sending_without_reply: still answer if the message was deleted.
        payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    return call(token, "sendMessage", payload)


def send_quiz(token: str, chat_id, poll: dict) -> dict:
    payload = {
        "chat_id": chat_id,
        "question": poll["question"],
        "options": [{"text": option} for option in poll["options"]],
        "type": "quiz",
        "correct_option_id": poll["correct_option_id"],
        "is_anonymous": True,
    }
    if poll.get("explanation"):
        payload["explanation"] = poll["explanation"]
    return call(token, "sendPoll", payload)
