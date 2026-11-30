"""
Runs one job on this PC (Roadmap M3b, D-11, D-21).

The job carries the user's own script. We load it as a module and call
run(text, llm), where llm is a small object that talks to the built-in
model. The script runs on the user's own PC with the user's own code,
the same as running it by hand.

This code is synchronous and runs in a background thread, so the
WebSocket keeps sending heartbeats while the model works.
"""

import threading
import traceback
import types
from typing import Callable

Report = Callable[[str, int | None], None]
SendPoll = Callable[[dict], None]


class Cancelled(Exception):
    """The user cancelled the job on the website."""


class ScriptError(Exception):
    """The script failed; the message is what the website shows."""


class ScriptLLM:
    """The `llm` a script receives."""

    def __init__(self, engine, report: Report, cancelled: threading.Event, send_poll: SendPoll | None = None):
        self._engine = engine
        self._report = report
        self._cancelled = cancelled
        self._send_poll = send_poll

    def chat(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 1024) -> str:
        """Send chat messages; with a JSON schema the reply is forced to match it."""
        if self._cancelled.is_set():
            raise Cancelled()
        return self._engine.complete(messages, schema=schema, max_tokens=max_tokens)

    def report(self, message: str, progress_pct: int | None = None) -> None:
        """Show a progress line on the website's job page."""
        if self._cancelled.is_set():
            raise Cancelled()
        self._report(str(message), progress_pct)

    def send_poll(self, poll: dict) -> None:
        """
        Send one finished poll now, so it reaches Telegram without waiting
        for the whole job. Still return every poll from run(), in the same
        order (or return [] if you sent them all this way).
        """
        if self._cancelled.is_set():
            raise Cancelled()
        if self._send_poll is not None:
            self._send_poll(poll)


def load_script(code: str, version: int):
    """Turn the script's source into its run function."""
    filename = f"{SCRIPT_FILE_PREFIX} v{version}>"
    module = types.ModuleType("user_script")
    module.__file__ = filename
    exec(compile(code, filename, "exec"), module.__dict__)  # noqa: S102 - the user's own script on their own PC
    run = getattr(module, "run", None)
    if not callable(run):
        raise ScriptError("The script has no run(text, llm) function.")
    return run


SCRIPT_FILE_PREFIX = "<your script"


def run_job(job: dict, engine, report: Report, cancelled: threading.Event, send_poll: SendPoll | None = None):
    """Run one job message from the core and return the script's output."""
    script = job.get("script")
    if not script:
        raise ScriptError(f"This worker cannot run '{job.get('task_type')}' jobs without a script yet.")
    try:
        run = load_script(script["code"], script["version"])
        report(f"Running your script v{script['version']}.", 0)
        return run(job["input"], ScriptLLM(engine, report, cancelled, send_poll))
    except (Cancelled, ScriptError):
        raise
    except Exception as err:
        raise ScriptError(script_error_text(err)) from None


def script_error_text(err: Exception) -> str:
    """
    The error plus the lines of the user's script it went through. Frames
    from the worker itself are left out: they mean nothing to the user and
    would show paths on this PC.
    """
    frames = [f for f in traceback.extract_tb(err.__traceback__) if f.filename.startswith(SCRIPT_FILE_PREFIX)]
    error = "".join(traceback.format_exception_only(type(err), err)).strip()
    where = "".join(traceback.format_list(frames[-8:])).rstrip()
    text = f"Your script failed: {error}"
    if where:
        text += f"\n{where}"
    return text[:2000]
