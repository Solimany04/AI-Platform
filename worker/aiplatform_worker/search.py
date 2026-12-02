"""
Search a chat by meaning, on this PC (V2-4, D-34).

A long chat does not fit in the model's context, so the summary script
asks for the parts that matter to the user's goal. This is RAG:

1. The messages are grouped into chunks of a few hundred words.
2. bge-m3 turns each chunk into a vector, a list of numbers where texts
   with similar meaning get similar vectors. It handles Arabic and
   English (owner's choice, 2026-12-02).
3. A question is turned into a vector the same way, and the chunks whose
   vectors point the same way (cosine similarity) come back first.

The vectors live in memory for one summary and are never saved, so
nothing about the chat stays on disk or leaves the PC.
"""

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Protocol

from .exports import DELETED, MEDIA, SYSTEM, Message
from .model import ModelSpec

# bge-m3 as GGUF, Q8_0 (about 600 MB). The SHA-256 is checked on download
# like the chat model (D-20); loading it with llama-cpp-python 0.3.2 is
# checked on the owner's PC with `aiplatform-worker check-search`.
EMBEDDING_MODEL = ModelSpec(
    name="bge-m3 (Q8_0)",
    filename="bge-m3-q8_0.gguf",
    url="https://huggingface.co/ggml-org/bge-m3-Q8_0-GGUF/resolve/main/bge-m3-q8_0.gguf",
)

CHUNK_CHARS = 1500  # about 300 to 400 words; well inside bge-m3's limit
BATCH = 16  # chunks embedded per call, so progress can be shown


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class Chunk:
    text: str  # the messages, one per line: "[2023-12-31 21:15] Sara: hi"
    first: int  # index of its first message in the chat
    start: datetime | None
    end: datetime | None


MEDIA_NAMES = {
    "image": "a photo",
    "video": "a video",
    "audio": "a voice message or audio",
    "sticker": "a sticker",
    "gif": "a GIF",
    "document": "a file",
}


def message_line(message: Message) -> str:
    """One line per message, so the model sees what happened, not only the text."""
    when = f"[{message.time:%Y-%m-%d %H:%M}] " if message.time else ""
    if message.kind == SYSTEM:
        return f"{when}(chat event) {message.text}"
    if message.kind == DELETED:
        return f"{when}{message.sender}: (deleted a message)"
    if message.kind == MEDIA:
        # Say plainly that the content is missing: a small model otherwise
        # invents what a voice note said (owner's test, 2026-12-02).
        sent = f"(sent {MEDIA_NAMES.get(message.media_type, 'a file')}; its content is not in the text)"
        caption = f" Caption: {message.text}" if message.text else ""
        return f"{when}{message.sender}: {sent}{caption}"
    return f"{when}{message.sender}: {message.text}"


def make_chunks(messages: list[Message], max_chars: int = CHUNK_CHARS) -> list[Chunk]:
    """Group messages in order; a chunk ends before it would pass max_chars."""
    chunks, lines, first = [], [], 0
    size = 0
    for i, message in enumerate(messages):
        line = message_line(message)[: max_chars * 2]  # one huge message can't fill the context
        if lines and size + len(line) > max_chars:
            chunks.append(_chunk(lines, messages, first, i))
            lines, first, size = [], i, 0
        lines.append(line)
        size += len(line) + 1
    if lines:
        chunks.append(_chunk(lines, messages, first, len(messages)))
    return chunks


def _chunk(lines: list[str], messages: list[Message], first: int, stop: int) -> Chunk:
    return Chunk("\n".join(lines), first, messages[first].time, messages[stop - 1].time)


def normalize(vector: list[float]) -> list[float]:
    length = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / length for x in vector]


class ChatIndex:
    """The chunks of one chat and their vectors, in memory only."""

    def __init__(self, chunks: list[Chunk], embedder: Embedder, progress: Callable[[int, int], None] | None = None):
        self.chunks = chunks
        self._embedder = embedder
        self._vectors: list[list[float]] = []
        for start in range(0, len(chunks), BATCH):
            batch = [chunk.text for chunk in chunks[start : start + BATCH]]
            self._vectors += [normalize(v) for v in embedder.embed(batch)]
            if progress:
                progress(len(self._vectors), len(chunks))

    def search(self, query: str, k: int = 8) -> list[Chunk]:
        """The k chunks closest in meaning to the query, closest first."""
        [q] = self._embedder.embed([query])
        q = normalize(q)
        scores = [sum(a * b for a, b in zip(q, v)) for v in self._vectors]
        best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [self.chunks[i] for i in best]


class LlamaEmbedder:
    """bge-m3 through llama.cpp, on the CPU."""

    def __init__(self, path):
        from llama_cpp import Llama  # imported here: loading the library is slow

        # A whole chunk goes through in one pass, so the batch sizes must fit it.
        self._llm = Llama(
            model_path=str(path), embedding=True, n_ctx=2048, n_batch=2048, n_ubatch=2048, verbose=False
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._llm.embed(texts)
