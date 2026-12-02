"""
Runs one chat summary on this PC (V2-4, D-34).

Nothing here talks to the website. The chat export, the goal and the
summary stay on this PC; the summary script is a local .py file the user
picks (owner, 2026-12-02), with examples/summary_script.py as the start.

The script defines run(chat, llm) and returns the summary as Markdown:
- chat.goal: what the user wants from the chat, in their own words.
- chat.messages: every message (exports.Message), oldest first.
- chat.chunks: the messages grouped into chunks of text, in order.
- chat.search(query, k=8): the k chunks closest in meaning to the query.
- llm: the same local model object quiz scripts get (jobs.ScriptLLM).
"""

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .exports import Message, read_export
from .jobs import Cancelled, ScriptError, ScriptLLM, load_script, script_error_text
from .search import Chunk, ChatIndex, Embedder, make_chunks

Report = Callable[[str, int | None], None]


@dataclass
class Chat:
    goal: str
    messages: list[Message]
    chunks: list[Chunk]
    _index: ChatIndex

    def search(self, query: str, k: int = 8) -> list[Chunk]:
        return self._index.search(query, k)


def summarize(
    script_file: Path,
    export_name: str,
    export_data: bytes,
    goal: str,
    engine,
    embedder: Embedder,
    report: Report,
    cancelled: threading.Event,
) -> str:
    """Read the export, index it, run the user's script; return Markdown."""
    goal = goal.strip()
    if not goal:
        raise ScriptError("Write what you want from this chat first.")
    try:
        code = Path(script_file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise ScriptError(f"Could not read the script file: {err}") from None
    try:
        run = load_script(code, version=1)
    except ScriptError:
        raise ScriptError("The script needs a top-level function run(chat, llm).") from None
    except Exception as err:  # a syntax error in the user's file
        raise ScriptError(script_error_text(err)) from None

    messages = read_export(export_name, export_data)
    report(f"Read {len(messages)} messages.", 0)
    chunks = make_chunks(messages)

    def indexing(done: int, total: int) -> None:
        if cancelled.is_set():
            raise Cancelled()
        report(f"Reading the chat for search: {done} of {total} parts.", done * 30 // total)

    chat = Chat(goal, messages, chunks, ChatIndex(chunks, embedder, progress=indexing))
    report("Running your summary script.", 30)
    try:
        result = run(chat, ScriptLLM(engine, report, cancelled))
    except (Cancelled, ScriptError):
        raise
    except Exception as err:
        raise ScriptError(script_error_text(err)) from None
    if not isinstance(result, str) or not result.strip():
        raise ScriptError("run(chat, llm) must return the summary as text.")
    report("Done.", 100)
    return result.strip()
