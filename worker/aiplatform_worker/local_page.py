"""
The local summary page (V2-4, D-34).

`aiplatform-worker summarize` serves a small page at http://127.0.0.1:8765
and opens it in the browser. The user picks a chat export (and their own
script, or the example), types a goal and reads the summary there.

Privacy: the server listens on 127.0.0.1 only, so other computers on the
network can't reach it, and nothing here talks to the website. The chat
goes from the browser to this program on the same PC and stays in memory.

Two checks stop other websites open in the same browser from using it:
- Host must be 127.0.0.1 or localhost (blocks DNS rebinding).
- Origin, when sent, must be this page; and requests are JSON, which a
  foreign page can't send here without a CORS preflight we never answer.

Python's standard library only (http.server): one summary at a time, run
in a background thread so the page can poll its progress and cancel it.
"""

import base64
import binascii
import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Callable

from .exports import MAX_EXPORT_BYTES, ExportError
from .jobs import Cancelled, ScriptError
from .summary import summarize

DEFAULT_PORT = 8765
EXAMPLE_SCRIPT = Path(__file__).resolve().parents[2] / "examples" / "summary_script.py"
MAX_BODY = MAX_EXPORT_BYTES * 2  # base64 makes the file about a third bigger, plus the script


class SummaryRun:
    """The one summary this page is working on, shared between requests."""

    def __init__(self, load_models: Callable[[Callable[[str, int | None], None]], tuple]):
        self._load_models = load_models  # returns (engine, embedder); loaded on first use
        self._models = None
        self._lock = threading.Lock()
        self.state = {"status": "idle", "progress": [], "summary": None, "error": None}
        self._cancelled = threading.Event()

    def start(self, export_name: str, export_data: bytes, script_code: str | None, goal: str) -> bool:
        with self._lock:
            if self.state["status"] == "running":
                return False
            self._cancelled = threading.Event()
            self.state = {"status": "running", "progress": [], "summary": None, "error": None}
        args = (export_name, export_data, script_code, goal, self._cancelled)
        threading.Thread(target=self._run, args=args, daemon=True).start()
        return True

    def cancel(self) -> None:
        self._cancelled.set()

    def _report(self, message: str, pct: int | None = None) -> None:
        self.state["progress"].append({"message": message, "pct": pct})

    def _run(self, export_name, export_data, script_code, goal, cancelled) -> None:
        try:
            if self._models is None:
                self._report("Loading the models (the first time can take a while).", None)
                self._models = self._load_models(self._report)
            engine, embedder = self._models
            if script_code is None:
                script_code = EXAMPLE_SCRIPT.read_text(encoding="utf-8")
            summary = summarize(script_code, export_name, export_data, goal, engine, embedder, self._report, cancelled)
            self.state.update(status="done", summary=summary)
        except Cancelled:
            self.state.update(status="cancelled")
        except (ScriptError, ExportError) as err:
            self.state.update(status="failed", error=str(err))
        except Exception as err:  # a model that won't load, out of memory...
            self.state.update(status="failed", error=f"Something went wrong: {err}")


def make_handler(run: SummaryRun, port_holder: dict):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # keep the console quiet
            pass

        def _allowed(self) -> bool:
            port = port_holder["port"]
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            if self.headers.get("Host") not in hosts:
                return False
            return origin is None or origin in {f"http://{h}" for h in hosts}

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data: dict) -> None:
            self._send(status, json.dumps(data).encode(), "application/json")

        def do_GET(self):
            if not self._allowed():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "Open this page at http://127.0.0.1."})
            if self.path == "/":
                page = resources.files("aiplatform_worker").joinpath("static/summary.html").read_bytes()
                return self._send(HTTPStatus.OK, page, "text/html; charset=utf-8")
            if self.path == "/status":
                return self._json(HTTPStatus.OK, run.state)
            return self._json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

        def do_POST(self):
            if not self._allowed() or self.headers.get("Content-Type") != "application/json":
                return self._json(HTTPStatus.FORBIDDEN, {"error": "Not allowed."})
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "The file is too big."})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "Bad request."})
            if self.path == "/cancel":
                run.cancel()
                return self._json(HTTPStatus.OK, {"ok": True})
            if self.path != "/summarize":
                return self._json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
            try:
                export_data = base64.b64decode(body.get("export_data", ""), validate=True)
            except (binascii.Error, TypeError):
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "Could not read the chat file."})
            script = body.get("script")
            if not run.start(str(body.get("export_name", "")), export_data, script, str(body.get("goal", ""))):
                return self._json(HTTPStatus.CONFLICT, {"error": "A summary is already running."})
            return self._json(HTTPStatus.ACCEPTED, {"ok": True})

    return Handler


def serve(run: SummaryRun, port: int | None = None) -> ThreadingHTTPServer:
    """Start the page on 127.0.0.1. Call serve_forever() on the result.

    port=None tries DEFAULT_PORT, then any free port: Windows reserves port
    ranges for Hyper-V and Docker, and 8765 can fall in one (WinError 10013
    on the owner's PC). A port the user asked for is not swapped. Port 0
    picks a free one.
    """
    port_holder = {"port": 0}
    handler = make_handler(run, port_holder)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", DEFAULT_PORT if port is None else port), handler)
    except OSError:
        if port is not None:
            raise
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port_holder["port"] = server.server_address[1]
    return server
