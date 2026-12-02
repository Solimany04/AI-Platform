import json
import threading
from pathlib import Path

import pytest

from aiplatform_worker.exports import ExportError
from aiplatform_worker.jobs import Cancelled, ScriptError
from aiplatform_worker.summary import summarize

SAMPLE = Path(__file__).resolve().parents[2] / "examples" / "summary_script.py"
CHAT = """\
31/12/2023, 21:15 - Sara: Exam moved to Sunday
31/12/2023, 21:16 - Omar: football tonight?
31/12/2023, 21:17 - Sara: exam room 4 at 9
"""


class FakeEmbedder:
    def embed(self, texts):
        return [[float(t.lower().count("exam")) + 0.01, float(t.lower().count("football")) + 0.01] for t in texts]


class FakeEngine:
    """Map step: returns the chunk's exam lines as notes. Reduce step: joins the notes."""

    def __init__(self):
        self.calls = []

    def complete(self, messages, schema=None, max_tokens=1024):
        self.calls.append(messages)
        text = messages[-1]["content"]
        if schema:
            lines = [line.split(": ", 1)[1] for line in text.splitlines() if "exam" in line.lower() and "] " in line]
            return json.dumps({"notes": lines})
        return "## Summary\n" + text.split("Notes:\n", 1)[1]


def run(tmp_path, script=None, chat=CHAT, goal="When is the exam?", cancelled=None):
    script_file = tmp_path / "script.py"
    script_file.write_text(script if script is not None else SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    reports = []
    engine = FakeEngine()
    result = summarize(
        script_file,
        "chat.txt",
        chat.encode(),
        goal,
        engine,
        FakeEmbedder(),
        lambda message, pct=None: reports.append((message, pct)),
        cancelled or threading.Event(),
    )
    return result, reports, engine


def test_sample_script_summarizes_toward_the_goal(tmp_path):
    result, reports, engine = run(tmp_path)
    assert result == "## Summary\n- Exam moved to Sunday\n- exam room 4 at 9"
    assert reports[0] == ("Read 3 messages.", 0)
    assert reports[-1] == ("Done.", 100)
    assert "When is the exam?" in engine.calls[-1][-1]["content"]


def test_nothing_about_the_goal(tmp_path):
    result, _, _ = run(tmp_path, chat="31/12/2023, 21:16 - Omar: football tonight?\n")
    assert result == "The chat has nothing about this goal."


def test_script_must_return_text(tmp_path):
    with pytest.raises(ScriptError, match="must return the summary as text"):
        run(tmp_path, script="def run(chat, llm):\n    return ['a']\n")


def test_script_without_run(tmp_path):
    with pytest.raises(ScriptError, match=r"run\(chat, llm\)"):
        run(tmp_path, script="x = 1\n")


def test_script_error_shows_the_users_line(tmp_path):
    with pytest.raises(ScriptError, match="ZeroDivisionError") as err:
        run(tmp_path, script="def run(chat, llm):\n    return 1 / 0\n")
    assert "line 2" in str(err.value)


def test_needs_a_goal(tmp_path):
    with pytest.raises(ScriptError, match="Write what you want"):
        run(tmp_path, goal="  ")


def test_bad_export_is_refused(tmp_path):
    with pytest.raises(ExportError):
        run(tmp_path, chat="just notes\n")


def test_cancel_stops_it(tmp_path):
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(Cancelled):
        run(tmp_path, cancelled=cancelled)
