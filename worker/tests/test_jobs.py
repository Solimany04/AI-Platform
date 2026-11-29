import asyncio
import json
import threading
from pathlib import Path

import pytest
from websockets.asyncio.server import serve

from aiplatform_worker import link
from aiplatform_worker.jobs import Cancelled, ScriptError, run_job

SAMPLE = Path(__file__).resolve().parents[2] / "examples" / "quiz_script.py"
QUESTIONS = "What is 2 + 2?\nA) 3\nB) 4\nAnswer: B\n\nCapital of Egypt?\n1- Giza\n2- Cairo\nAnswer: Cairo"


class FakeEngine:
    """Stands in for llama.cpp: answers every question with option 2, or with the given replies in turn."""

    def __init__(self, replies=None):
        self.calls = []
        self.replies = list(replies or [])

    def complete(self, messages, schema=None, max_tokens=1024):
        self.calls.append((messages, schema))
        if self.replies:
            return json.dumps(self.replies.pop(0))
        question = messages[-1]["content"].splitlines()[0]
        return json.dumps(
            {
                "question": question,
                "options": ["first", "second"],
                "correct_answer": "second",
                "correct_option_id": 1,
                "explanation": "",
            }
        )


def job(code, text=QUESTIONS, version=1):
    return {"job_id": "j1", "task_type": "quiz", "script": {"code": code, "version": version}, "input": text}


def run(code, text=QUESTIONS, engine=None, cancelled=None):
    reports = []
    output = run_job(
        job(code, text), engine or FakeEngine(), lambda m, p=None: reports.append((m, p)), cancelled or threading.Event()
    )
    return output, reports


def test_sample_script_turns_questions_into_polls():
    engine = FakeEngine()
    polls, reports = run(SAMPLE.read_text(), engine=engine)
    assert polls == [
        {"question": "What is 2 + 2?", "options": ["first", "second"], "correct_option_id": 1},
        {"question": "Capital of Egypt?", "options": ["first", "second"], "correct_option_id": 1},
    ]
    assert reports == [("Running your script v1.", 0), ("Question 1 of 2", 0), ("Question 2 of 2", 50)]
    messages, schema = engine.calls[0]
    assert len(engine.calls) == 2  # one model call per question
    assert schema["additionalProperties"] is False  # strict JSON
    assert messages[0]["role"] == "system" and messages[-1]["content"].startswith("What is 2 + 2?")


def test_sample_script_keeps_the_explanation():
    reply = {"question": "Q", "options": ["a", "b"], "correct_answer": "a", "correct_option_id": 0, "explanation": "Why."}
    polls, _ = run(SAMPLE.read_text(), text="Q\nA) a\nB) b\nAnswer: A", engine=FakeEngine([reply]))
    assert polls == [{"question": "Q", "options": ["a", "b"], "correct_option_id": 0, "explanation": "Why."}]


def test_sample_script_asks_the_model_to_fix_a_wrong_number():
    wrong = {"question": "Q", "options": ["a", "b"], "correct_answer": "b", "correct_option_id": 0, "explanation": ""}
    fixed = dict(wrong, correct_option_id=1)
    engine = FakeEngine([wrong, fixed])
    polls, _ = run(SAMPLE.read_text(), text="Q\nA) a\nB) b\nAnswer: B", engine=engine)
    assert polls[0]["correct_option_id"] == 1
    feedback = engine.calls[1][0][-1]["content"]
    assert feedback.startswith("Your JSON has a problem") and "options[0]" in feedback


def test_sample_script_skips_a_question_after_two_bad_replies():
    bad = {"question": "Q", "options": ["a", "b"], "correct_answer": "a", "correct_option_id": 5, "explanation": ""}
    polls, reports = run(SAMPLE.read_text(), engine=FakeEngine([bad, bad]))
    assert polls == [{"question": "Capital of Egypt?", "options": ["first", "second"], "correct_option_id": 1}]
    assert any(m.startswith("Skipped question 1: correct_option_id is 5") for m, _ in reports)
    assert reports[-1][0] == "Done with 1 of 2 questions. Skipped: 1."


def test_sample_script_fails_when_every_question_fails():
    bad = {"question": "Q", "options": ["a", "b"], "correct_answer": "a", "correct_option_id": 5, "explanation": ""}
    with pytest.raises(ScriptError, match="Every question failed"):
        run(SAMPLE.read_text(), text="Q\nA) a\nB) b", engine=FakeEngine([bad, bad]))


def test_script_error_shows_the_script_line():
    with pytest.raises(ScriptError) as err:
        run("def run(text, llm):\n    return 1 / 0\n")
    message = str(err.value)
    assert message.startswith("Your script failed: ZeroDivisionError: division by zero")
    assert '<your script v1>", line 2, in run' in message
    assert "aiplatform_worker" not in message  # no worker internals or local paths


def test_script_without_run():
    with pytest.raises(ScriptError, match="no run"):
        run("x = 1\n")


def test_cancel_stops_at_the_next_model_call():
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(Cancelled):
        run(SAMPLE.read_text(), cancelled=cancelled)


def test_session_runs_a_job_end_to_end():
    """A fake core hands out one job and collects what the worker sends."""
    received = []

    async def handler(ws):
        await ws.send(json.dumps({"type": "welcome", "name": "laptop", "worker_id": "1"}))
        assert json.loads(await ws.recv())["type"] == "models"
        assert json.loads(await ws.recv())["type"] == "job_request"
        await ws.send(json.dumps({"type": "job", **job(SAMPLE.read_text())}))
        while True:
            message = json.loads(await ws.recv())
            received.append(message)
            if message["type"] == "job_request":  # free again after the job
                break
        await ws.close()

    async def main():
        server = await serve(handler, "127.0.0.1", 0)
        url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/ws/worker/"
        async with server:
            await link.session(url, "tok", heartbeat=60, engine=FakeEngine())

    asyncio.run(asyncio.wait_for(main(), timeout=10))
    kinds = [m["type"] for m in received]
    assert kinds == ["job_progress"] * 3 + ["job_result", "job_request"]
    assert received[1]["message"] == "Question 1 of 2"
    assert len(received[3]["output"]) == 2 and received[3]["job_id"] == "j1"


def test_sample_script_asks_the_model_to_remove_the_answer_mark():
    # Seen on the owner's PC: the model kept the * that marked the correct choice.
    marked = {
        "question": "Water boils at?",
        "options": ["50 C", "100 C *"],
        "correct_answer": "100 C",
        "correct_option_id": 1,
        "explanation": "",
    }
    fixed = dict(marked, options=["50 C", "100 C"])
    engine = FakeEngine([marked, fixed])
    polls, _ = run(SAMPLE.read_text(), text="Water boils at?\n50 C\n100 C *", engine=engine)
    assert polls == [{"question": "Water boils at?", "options": ["50 C", "100 C"], "correct_option_id": 1}]
    feedback = engine.calls[1][0][-1]["content"]
    assert '"100 C *" still has the mark' in feedback and "options[" not in feedback
