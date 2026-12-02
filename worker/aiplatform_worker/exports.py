"""
Reads chat exports into a plain list of messages (V2-4, D-34).

Chat summaries run only on this PC: the export is read here and never
sent to the website. Two formats are supported:

- WhatsApp "Export chat" .txt (Android and iPhone, any phone language)
- Telegram Desktop "Export chat history" as JSON (result.json)

Both become the same Message list, so the summary code does not care
where a chat came from. Nothing is dropped (owner, 2026-12-02): system
lines ("Sara added Omar"), deleted messages and photos stay in the list
with a kind, because they are part of what happened in the chat. A photo
keeps its file name when the chat was exported with media, so a later
step can describe the picture.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime

MAX_EXPORT_BYTES = 50_000_000


class ExportError(ValueError):
    """The file can't be read as a chat; the message says why, for the user."""


TEXT, MEDIA, DELETED, SYSTEM = "text", "media", "deleted", "system"


@dataclass(frozen=True)
class Message:
    sender: str  # empty for system lines
    time: datetime | None
    text: str  # for media: the caption, if any
    kind: str = TEXT
    media_type: str | None = None  # image, video, audio, sticker, document, gif
    media_file: str | None = None  # file name inside the export, when it has media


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

# What WhatsApp writes instead of a photo, voice note or deleted message,
# in English and Arabic phone settings.
_DELETED = ("this message was deleted", "you deleted this message", "تم حذف هذه الرسالة", "لقد حذفت هذه الرسالة")
_OMITTED = {  # iPhone: "image omitted"; Android: "<Media omitted>" (type unknown)
    "image omitted": "image",
    "video omitted": "video",
    "audio omitted": "audio",
    "sticker omitted": "sticker",
    "document omitted": "document",
    "gif omitted": "gif",
    "<media omitted>": None,
    "<تم استبعاد الوسائط>": None,
}
# Exported with media: "IMG-20231231-WA0001.jpg (file attached)" on Android,
# "<attached: 00000012-PHOTO-2023-12-31-21-15-30.jpg>" on iPhone.
_ATTACHED = re.compile(r"^(?:<attached: (?P<ios>[^>]+)>|(?P<android>\S+\.\w{2,4}) \(file attached\))\s*(?P<caption>.*)$", re.S)
_FILE_TYPES = {
    "IMG": "image", "PHOTO": "image", "VID": "video", "VIDEO": "video", "AUD": "audio",
    "AUDIO": "audio", "PTT": "audio", "STK": "sticker", "STICKER": "sticker", "DOC": "document",
    "GIF": "gif",
}


def _clean(line: str) -> str:
    return _INVISIBLE.sub("", line).replace(" ", " ").replace(" ", " ").translate(_DIGITS)


def read_whatsapp_txt(text: str) -> list[Message]:
    raw = []  # [date parts, time, am/pm, sender, text], dates parsed later
    for line in text.replace("\r\n", "\n").split("\n"):
        line = _clean(line)
        match = _HEADER.match(line)
        if match:
            sender, sep, body = match["rest"].partition(": ")
            if not sep:  # "Sara added Omar": a system line, no sender
                sender, body = "", match["rest"]
            parts = [int(p) for p in re.split(r"[./-]", match["date"])]
            raw.append([parts, match["time"], match["ampm"], sender.strip(), body])
        elif raw:
            raw[-1][4] += "\n" + line  # a message with several lines
    day_first = _day_comes_first([entry[0] for entry in raw])
    messages = []
    for parts, clock, ampm, sender, body in raw:
        body = body.strip()
        if not body:
            continue
        when = _to_datetime(parts, clock, ampm, day_first)
        messages.append(_whatsapp_message(sender, when, body))
    return messages


def _whatsapp_message(sender: str, when: datetime | None, body: str) -> Message:
    if not sender:
        return Message("", when, body, SYSTEM)
    lower = body.lower()
    if lower.startswith(_DELETED):
        return Message(sender, when, "", DELETED)
    for placeholder, media_type in _OMITTED.items():
        if lower.startswith(placeholder):
            return Message(sender, when, body[len(placeholder) :].strip(), MEDIA, media_type)
    attached = _ATTACHED.match(body)
    if attached:
        name = attached["ios"] or attached["android"]
        return Message(sender, when, attached["caption"].strip(), MEDIA, _media_type(name), name)
    return Message(sender, when, body)


def _media_type(filename: str) -> str | None:
    for part in re.split(r"[-_.]", filename.upper()):
        if part in _FILE_TYPES:
            return _FILE_TYPES[part]
    return None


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
        if not isinstance(item, dict):
            continue
        when = _telegram_time(item.get("date"))
        text = _telegram_text(item.get("text", "")).strip()
        if item.get("type") == "service":  # joins, pins, calls, title changes
            action = str(item.get("action", "")).replace("_", " ")
            line = " ".join(part for part in (str(item.get("actor") or ""), action, text) if part)
            if line:
                messages.append(Message("", when, line, SYSTEM))
            continue
        if item.get("type") != "message":
            continue
        sender = str(item.get("from") or "Unknown")
        if "photo" in item:
            messages.append(Message(sender, when, text, MEDIA, "image", _telegram_file(item["photo"])))
        elif "file" in item or "media_type" in item:
            media_type = _TELEGRAM_MEDIA.get(item.get("media_type"), "document")
            messages.append(Message(sender, when, text, MEDIA, media_type, _telegram_file(item.get("file"))))
        elif text:
            messages.append(Message(sender, when, text))
    return messages


_TELEGRAM_MEDIA = {
    "sticker": "sticker",
    "animation": "gif",
    "video_file": "video",
    "video_message": "video",
    "voice_message": "audio",
    "audio_file": "audio",
}


def _telegram_file(path) -> str | None:
    """Telegram writes a path when exported with media, else a note like "(File not included...)"."""
    if isinstance(path, str) and path and not path.startswith("("):
        return path
    return None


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
