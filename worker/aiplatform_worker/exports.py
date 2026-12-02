"""
Reads chat exports into a plain list of messages (V2-4, D-34).

Chat summaries run only on this PC: the export is read here and never
sent to the website. Two formats are supported:

- WhatsApp "Export chat" .txt (Android and iPhone, any phone language)
- Telegram Desktop "Export chat history" as JSON (result.json)

Both become the same Message list, so the summary code does not care
where a chat came from.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime

MAX_EXPORT_BYTES = 50_000_000


class ExportError(ValueError):
    """The file can't be read as a chat; the message says why, for the user."""


@dataclass(frozen=True)
class Message:
    sender: str
    time: datetime | None
    text: str


def read_export(filename: str, data: bytes) -> list[Message]:
    """Pick the reader by file type; refuse anything else."""
    if len(data) > MAX_EXPORT_BYTES:
        raise ExportError(f"The file is too big (limit {MAX_EXPORT_BYTES // 1_000_000} MB).")
    name = filename.lower()
    if name.endswith(".json"):
        messages = read_telegram_json(data)
    elif name.endswith(".txt"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ExportError("The .txt file is not UTF-8. Export the chat again from WhatsApp.") from None
        messages = read_whatsapp_txt(text)
    else:
        raise ExportError("Pick a WhatsApp .txt export or a Telegram Desktop result.json.")
    if not messages:
        raise ExportError("No messages found in this file.")
    return messages


# --- WhatsApp ----------------------------------------------------------------

# Arabic-Indic and Persian digits, so phones set to Arabic parse the same.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Invisible marks WhatsApp puts around names and times (LTR/RTL marks,
# narrow no-break space before AM/PM).
_INVISIBLE = re.compile("[‎‏‪-‮⁦-⁩]")

# One message starts with a date and time, for example:
#   Android: 31/12/2023, 21:15 - Sara: hi      12/31/23, 9:15 PM - Sara: hi
#   iPhone:  [31/12/2023, 21:15:30] Sara: hi
_HEADER = re.compile(
    r"^\[?(?P<date>\d{1,4}[./-]\d{1,2}[./-]\d{1,4})[,،]?\s+"
    r"(?P<time>\d{1,2}[:.]\d{2}(?:[:.]\d{2})?)"
    r"(?:\s*(?P<ampm>[AaPp]\.?\s?[Mm]\.?|ص|م))?"
    r"\]?\s*(?:-\s*)?(?P<rest>.*)$"
)

# What WhatsApp writes instead of a photo, voice note or deleted message.
_PLACEHOLDERS = (
    "<media omitted>",
    "<attached:",
    "image omitted",
    "video omitted",
    "audio omitted",
    "sticker omitted",
    "document omitted",
    "gif omitted",
    "this message was deleted",
    "you deleted this message",
)


def _clean(line: str) -> str:
    return _INVISIBLE.sub("", line).replace(" ", " ").replace(" ", " ").translate(_DIGITS)


def read_whatsapp_txt(text: str) -> list[Message]:
    raw = []  # (date parts, time, am/pm, sender, text), dates parsed later
    for line in text.replace("\r\n", "\n").split("\n"):
        line = _clean(line)
        match = _HEADER.match(line)
        if match:
            sender, sep, body = match["rest"].partition(": ")
            if not sep:
                # "Sara added Omar", "Messages are end-to-end encrypted": not a message.
                raw.append(None)
                continue
            parts = [int(p) for p in re.split(r"[./-]", match["date"])]
            raw.append([parts, match["time"], match["ampm"], sender.strip(), body])
        elif raw and raw[-1] is not None:
            raw[-1][4] += "\n" + line  # a message with several lines
    entries = [entry for entry in raw if entry is not None]
    day_first = _day_comes_first([entry[0] for entry in entries])
    messages = []
    for parts, clock, ampm, sender, body in entries:
        body = body.strip()
        if not body or body.lower().startswith(_PLACEHOLDERS):
            continue
        messages.append(Message(sender, _to_datetime(parts, clock, ampm, day_first), body))
    return messages


def _day_comes_first(dates: list[list[int]]) -> bool:
    """31/12 or 12/31? The export doesn't say, so look at all the dates."""
    for parts in dates:
        if parts[0] > 31:  # 2023-12-31
            return False
        if parts[0] > 12:
            return True
        if parts[1] > 12:
            return False
    return True  # can't tell; most of the world writes the day first


def _to_datetime(parts: list[int], clock: str, ampm: str | None, day_first: bool) -> datetime | None:
    if parts[0] > 31:
        year, month, day = parts
    elif day_first:
        day, month, year = parts
    else:
        month, day, year = parts
    if year < 100:
        year += 2000
    pieces = [int(p) for p in re.split(r"[:.]", clock)]
    hour, minute = pieces[0], pieces[1]
    second = pieces[2] if len(pieces) > 2 else 0
    if ampm:
        pm = ampm.lower().startswith("p") or ampm == "م"
        hour = hour % 12 + (12 if pm else 0)
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None  # an odd date shouldn't lose the message


# --- Telegram Desktop ---------------------------------------------------------


def read_telegram_json(data: bytes) -> list[Message]:
    try:
        export = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ExportError("This is not a valid Telegram JSON export.") from None
    if not isinstance(export, dict) or not isinstance(export.get("messages"), list):
        if isinstance(export, dict) and "chats" in export:
            raise ExportError("This is a whole-account export. Export one chat instead (chat menu > Export chat history).")
        raise ExportError("This is not a Telegram chat export (no messages list).")
    messages = []
    for item in export["messages"]:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue  # service messages: joins, pins, calls
        text = _telegram_text(item.get("text", "")).strip()
        if not text:
            continue  # a photo or sticker with no caption
        sender = item.get("from") or item.get("actor") or "Unknown"
        messages.append(Message(str(sender), _telegram_time(item.get("date")), text))
    return messages


def _telegram_text(text) -> str:
    """Telegram stores formatted text as a list of plain strings and {"text": ...} pieces."""
    if isinstance(text, str):
        return text
    if isinstance(text, list):
        return "".join(piece if isinstance(piece, str) else str(piece.get("text", "")) for piece in text)
    return ""


def _telegram_time(value) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
