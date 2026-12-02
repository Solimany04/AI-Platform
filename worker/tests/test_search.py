from datetime import datetime

from aiplatform_worker.exports import Message
from aiplatform_worker.search import ChatIndex, make_chunks, message_line, normalize

TOPICS = ["exam", "football", "recipe"]


class FakeEmbedder:
    """Stands in for bge-m3: one dimension per topic word, counted in the text."""

    def __init__(self):
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        return [[float(text.lower().count(word)) + 0.01 for word in TOPICS] for text in texts]


def chat(*texts):
    return [Message("Sara", datetime(2024, 1, 1, 10, i), text) for i, text in enumerate(texts)]


def test_message_line():
    assert message_line(chat("hi")[0]) == "[2024-01-01 10:00] Sara: hi"
    assert message_line(Message("Omar", None, "hi")) == "Omar: hi"
    assert message_line(Message("", None, "Sara added Omar", "system")) == "(chat event) Sara added Omar"
    assert message_line(Message("Omar", None, "", "deleted")) == "Omar: (deleted a message)"
    assert message_line(Message("Omar", None, "Room 4", "media", "image")) == (
        "Omar: (sent a photo; its content is not in the text) Caption: Room 4"
    )
    assert message_line(Message("Omar", None, "", "media", "audio")) == (
        "Omar: (sent a voice message or audio; its content is not in the text)"
    )
    assert message_line(Message("Omar", None, "", "media")) == "Omar: (sent a file; its content is not in the text)"


def test_chunks_keep_order_and_stay_under_the_limit():
    messages = chat(*[f"message number {i}" for i in range(50)])
    chunks = make_chunks(messages, max_chars=200)
    assert len(chunks) > 1
    assert all(len(chunk.text) <= 200 for chunk in chunks)
    assert "\n".join(chunk.text for chunk in chunks) == "\n".join(message_line(m) for m in messages)
    assert chunks[1].first == chunks[0].text.count("\n") + 1
    assert chunks[0].start == messages[0].time


def test_one_long_message_is_cut():
    [chunk] = make_chunks(chat("x" * 10_000), max_chars=100)
    assert len(chunk.text) == 200


def test_search_returns_closest_chunks_first():
    messages = chat("football tonight?", "exam on sunday", "exam room 4, football after", "recipe for koshary")
    chunks = make_chunks(messages, max_chars=30)  # every line is longer, so one message per chunk
    progress = []
    index = ChatIndex(chunks, FakeEmbedder(), progress=lambda done, total: progress.append((done, total)))
    assert progress == [(4, 4)]
    best = index.search("when is the exam", k=2)
    assert [chunk.first for chunk in best] == [1, 2]  # all about the exam, then half about it


def test_normalize():
    assert normalize([3.0, 4.0]) == [0.6, 0.8]
    assert normalize([0.0, 0.0]) == [0.0, 0.0]
