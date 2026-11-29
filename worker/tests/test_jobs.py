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
    """Stands in for llama.cpp: returns a fixed reply and records the calls."""

    def __init__(self, reply=None):
        self.calls = []
        self.reply = reply or {"question": "Pick one", "options": ["x", "y"], "answer": "y", "explanation": ""}

    def complete(self, messages, schema=None, max_tokens=1024):
        self.calls.append((messages, schema))
        return json.dumps(self.reply)


def job(code, text=QUESTIONS, version=1):
    return {"job_id": "j1", "task_type": "quiz", "script": {"code": code, "version": version}, "input": text}


def run(code, text=QUESTIONS, engine=None, cancelled=None):
    reports = []
    output = run_job(
        job(code, text), engine or FakeEngine(), lambda m, p=None: reports.append((m, p)), cancelled or threading.Event()
    )
    return output, reports


def test_sample_script_reads_usual_format_without_the_model():
    engine = FakeEngine()
    polls, reports = run(SAMPLE.read_text(), engine=engine)
    assert polls == [
        {"question": "What is 2 + 2?", "options": ["3", "4"], "correct_option_id": 1},
        {"question": "Capital of Egypt?", "options": ["Giza", "Cairo"], "correct_option_id": 1},
    ]
    assert reports == [("Running your script v1.", 0), ("Question 1 of 2", 0), ("Question 2 of 2", 50)]
    assert engine.calls == []


def test_sample_script_reads_arabic_labels_and_explanations():
    text = "ما عاصمة مصر؟\nأ) الإسكندرية\nب) القاهرة\nالإجابة: ب\nالشرح: القاهرة هي العاصمة."
    polls, _ = run(SAMPLE.read_text(), text=text)
    assert polls == [
        {
            "question": "ما عاصمة مصر؟",
            "options": ["الإسكندرية", "القاهرة"],
            "correct_option_id": 1,
            "explanation": "القاهرة هي العاصمة.",
        }
    ]


def test_sample_script_asks_the_model_for_other_formats():
    engine = FakeEngine()
    polls, _ = run(SAMPLE.read_text(), text="Pick one: x or y? It is y", engine=engine)
    assert polls == [{"question": "Pick one", "options": ["x", "y"], "correct_option_id": 1}]
    assert engine.calls[0][1]["required"] == ["question", "options", "answer", "explanation"]  # schema passed


def test_sample_script_rejects_text_the_model_made_up():
    engine = FakeEngine({"question": "Pick one", "options": ["x", "z"], "answer": "z", "explanation": ""})
    with pytest.raises(ScriptError, match="Question 1: the model changed the text"):
        run(SAMPLE.read_text(), text="Pick one: x or y? It is y", engine=engine)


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
