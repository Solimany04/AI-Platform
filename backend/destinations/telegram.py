"""
The few Telegram Bot API calls we need, with plain urllib (no extra
library). The API lives at https://api.telegram.org/bot<token>/<method>.
Tests replace `call` so nothing reaches Telegram.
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


def recent_chats(token: str) -> list[dict]:
    """
    Chats the bot has heard from lately: private chats where someone wrote
    to it, and groups or channels it was added to. Telegram keeps these
    updates for 24 hours.
    """
    updates = call(token, "getUpdates", {"allowed_updates": ["message", "channel_post", "my_chat_member"]})
    chats = {}
    for update in updates:
        for key in ("message", "channel_post", "my_chat_member"):
            chat = (update.get(key) or {}).get("chat")
            if chat:
                title = chat.get("title") or " ".join(
                    part for part in (chat.get("first_name"), chat.get("last_name")) if part
                ) or chat.get("username") or str(chat["id"])
                chats[chat["id"]] = {"id": chat["id"], "type": chat.get("type", "private"), "title": title}
    return list(chats.values())


def send_message(token: str, chat_id, text: str) -> dict:
    return call(token, "sendMessage", {"chat_id": chat_id, "text": text})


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
