import json
from datetime import datetime

import pytest

from aiplatform_worker.exports import DELETED, MEDIA, SYSTEM, ExportError, Message, read_export

ANDROID = """\
31/12/2023, 21:15 - Messages and calls are end-to-end encrypted. No one outside of this chat can read them.
31/12/2023, 21:15 - Sara: Exam moved to Sunday
31/12/2023, 21:16 - Omar: Which room?
It's not on the site
31/12/2023, 21:17 - Sara: <Media omitted>
31/12/2023, 21:18 - Omar: This message was deleted
01/01/2024, 08:05 - Sara added Laila
01/01/2024, 08:06 - Laila: Thanks: room 4
01/01/2024, 08:07 - Laila: IMG-20240101-WA0003.jpg (file attached)
The timetable
"""

IPHONE = (
    "[12/31/23, 9:15:30 PM] Sara: Exam moved to Sunday\n"
    "‎[12/31/23, 9:16:02 PM] Omar: ‎image omitted\n"
    "[1/2/24, 8:05:00\u202fAM] Omar: ok\n"
    "[1/2/24, 8:06:00\u202fAM] Omar: <attached: 00000012-PHOTO-2024-01-02-08-06-00.jpg>\n"
)

ARABIC_PHONE = "٣١‏/١٢‏/٢٠٢٣، ٩:١٥ م - سارة: الامتحان يوم الأحد\n"


def test_android_export():
    messages = read_export("WhatsApp Chat with Class.txt", ANDROID.encode())
    encrypted = "Messages and calls are end-to-end encrypted. No one outside of this chat can read them."
    assert messages == [
        Message("", datetime(2023, 12, 31, 21, 15), encrypted, SYSTEM),
        Message("Sara", datetime(2023, 12, 31, 21, 15), "Exam moved to Sunday"),
        Message("Omar", datetime(2023, 12, 31, 21, 16), "Which room?\nIt's not on the site"),
        Message("Sara", datetime(2023, 12, 31, 21, 17), "", MEDIA),
        Message("Omar", datetime(2023, 12, 31, 21, 18), "", DELETED),
        Message("", datetime(2024, 1, 1, 8, 5), "Sara added Laila", SYSTEM),
        Message("Laila", datetime(2024, 1, 1, 8, 6), "Thanks: room 4"),
        Message("Laila", datetime(2024, 1, 1, 8, 7), "The timetable", MEDIA, "image", "IMG-20240101-WA0003.jpg"),
    ]


def test_iphone_export_with_month_first_and_am_pm():
    messages = read_export("_chat.txt", IPHONE.encode())
    assert [(m.sender, m.time, m.text, m.kind, m.media_type) for m in messages] == [
        ("Sara", datetime(2023, 12, 31, 21, 15, 30), "Exam moved to Sunday", "text", None),
        ("Omar", datetime(2023, 12, 31, 21, 16, 2), "", "media", "image"),
        ("Omar", datetime(2024, 1, 2, 8, 5), "ok", "text", None),
        ("Omar", datetime(2024, 1, 2, 8, 6), "", "media", "image"),
    ]
    assert messages[-1].media_file == "00000012-PHOTO-2024-01-02-08-06-00.jpg"


def test_phone_set_to_arabic():
    for text in (ARABIC_PHONE, ARABIC_PHONE.replace("،", ",")):
        [message] = read_export("chat.txt", text.encode())
        assert message == Message("سارة", datetime(2023, 12, 31, 21, 15), "الامتحان يوم الأحد")


def test_ambiguous_dates_read_day_first():
    [message] = read_export("chat.txt", "02/03/2024, 10:00 - Sara: hi\n".encode())
    assert message.time == datetime(2024, 3, 2, 10, 0)


def test_telegram_json():
    export = {
        "name": "Class",
        "type": "private_group",
        "messages": [
            {"id": 1, "type": "service", "date": "2023-12-31T21:00:00", "actor": "Sara", "action": "create_group"},
            {"id": 2, "type": "message", "date": "2023-12-31T21:15:00", "from": "Sara", "text": "Exam moved to Sunday"},
            {"id": 3, "type": "message", "date": "2023-12-31T21:16:00", "from": "Omar", "text": ["See ", {"type": "link", "text": "the site"}]},
            {"id": 4, "type": "message", "date": "2023-12-31T21:17:00", "from": "Omar", "photo": "photos/1.jpg", "text": "Room 4"},
            {"id": 5, "type": "message", "date": "2023-12-31T21:18:00", "from": "Sara", "file": "(File not included. Change data exporting settings to download.)", "media_type": "voice_message", "text": ""},
        ],
    }
    messages = read_export("result.json", json.dumps(export).encode())
    assert messages == [
        Message("", datetime(2023, 12, 31, 21, 0), "Sara create group", SYSTEM),
        Message("Sara", datetime(2023, 12, 31, 21, 15), "Exam moved to Sunday"),
        Message("Omar", datetime(2023, 12, 31, 21, 16), "See the site"),
        Message("Omar", datetime(2023, 12, 31, 21, 17), "Room 4", MEDIA, "image", "photos/1.jpg"),
        Message("Sara", datetime(2023, 12, 31, 21, 18), "", MEDIA, "audio"),
    ]


@pytest.mark.parametrize(
    ("name", "data", "error"),
    [
        ("chat.pdf", b"%PDF", "WhatsApp .txt"),
        ("chat.txt", "سؤال".encode("cp1256"), "not UTF-8"),
        ("chat.txt", b"just some notes\n", "No messages"),
        ("result.json", b"{not json", "not a valid"),
        ("result.json", b'{"chats": {"list": []}}', "whole-account"),
        ("result.json", b'{"messages": []}', "No messages"),
    ],
)
def test_refuses_what_it_cannot_read(name, data, error):
    with pytest.raises(ExportError, match=error):
        read_export(name, data)
