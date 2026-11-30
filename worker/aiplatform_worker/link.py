"""
Keeps this PC connected to the core over WebSocket (D-14).

- Sends the token in the Authorization header when connecting.
- Sends a heartbeat every 30 seconds so the website shows "online".
- If the connection drops, waits and tries again: 1s, 2s, 4s ... up to 30s.
- If the server says the token is invalid or revoked (close code 4001),
  stops for good: the user has to pair again.
- Runs jobs one at a time (M3b): asks for a job when free, runs it in a
  background thread, sends progress and the result back.
"""

import asyncio
import json
import logging
import threading

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus

log = logging.getLogger("aiplatform_worker")

HEARTBEAT_SECONDS = 30
MAX_BACKOFF_SECONDS = 30
CLOSE_UNAUTHORIZED = 4001


class Unauthorized(Exception):
    pass


class JobRunner:
    """Runs the jobs the core sends, one at a time."""

    def __init__(self, ws, engine):
        self.ws = ws
        self.engine = engine
        self.task: asyncio.Task | None = None
        self.job_id: str | None = None
        self.cancelled = threading.Event()
        self.waiting = False  # a job_request is out and not answered yet

    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    async def request(self):
        # One question at a time, so the core never hands us two jobs.
        if not self.busy and not self.waiting:
            self.waiting = True
            await self.send({"type": "job_request"})

    def answered(self):
        self.waiting = False

    async def send(self, message: dict):
        try:
            await self.ws.send(json.dumps(message))
        except ConnectionClosed:
            pass  # the connection dropped; the core already failed the job

    def start(self, job: dict):
        self.job_id = job["job_id"]
        self.cancelled = threading.Event()
        self.task = asyncio.create_task(self._run(job))

    def cancel(self, job_id: str):
        if job_id == self.job_id:
            self.cancelled.set()

    async def _run(self, job: dict):
        from .jobs import Cancelled, ScriptError, run_job

        loop = asyncio.get_running_loop()
        job_id = job["job_id"]
        log.info("Job %s started.", job_id[:8])

        def send_now(message):
            # Called from the job thread: hand the send to the event loop and
            # wait until it is out, so nothing arrives after the result.
            sent = asyncio.run_coroutine_threadsafe(self.send(message), loop)
            try:
                sent.result(timeout=10)
            except Exception:  # noqa: BLE001 - a lost update must not fail the job
                pass

        def report(message, progress_pct=None):
            send_now({"type": "job_progress", "job_id": job_id, "message": message, "progress_pct": progress_pct})

        def send_poll(poll):
            send_now({"type": "job_poll", "job_id": job_id, "poll": poll})

        try:
            output = await asyncio.to_thread(run_job, job, self.engine, report, self.cancelled, send_poll)
        except Cancelled:
            log.info("Job %s cancelled.", job_id[:8])
        except ScriptError as err:
            log.warning("Job %s failed: %s", job_id[:8], str(err).splitlines()[-1])
            await self.send({"type": "job_failed", "job_id": job_id, "error": str(err)})
        else:
            if self.cancelled.is_set():
                log.info("Job %s cancelled.", job_id[:8])
            else:
                await self.send({"type": "job_result", "job_id": job_id, "output": output})
                log.info("Job %s done.", job_id[:8])
        finally:
            self.job_id = None
        # Free again: ask for the next job. (self.busy is still true here,
        # because this task is the one finishing, so send directly.)
        self.waiting = True
        await self.send({"type": "job_request"})


def websocket_url(server: str) -> str:
    """http://host -> ws://host/ws/worker/, https -> wss."""
    if server.startswith("https://"):
        base = "wss://" + server[len("https://"):]
    elif server.startswith("http://"):
        base = "ws://" + server[len("http://"):]
    else:
        base = server
    return base.rstrip("/") + "/ws/worker/"


async def session(
    url: str, token: str, heartbeat: float = HEARTBEAT_SECONDS, models: list | None = None, engine=None
) -> None:
    """One connection, from open to close. Without an engine, no jobs are taken."""
    async with connect(url, additional_headers={"Authorization": f"Bearer {token}"}) as ws:
        runner = JobRunner(ws, engine) if engine is not None else None

        async def beat():
            while True:
                await asyncio.sleep(heartbeat)
                await ws.send(json.dumps({"type": "heartbeat"}))

        beater = asyncio.create_task(beat())
        try:
            async for raw in ws:
                message = json.loads(raw)
                if message.get("type") == "welcome":
                    log.info("Connected as '%s'. Waiting for jobs. Press Ctrl+C to stop.", message["name"])
                    # Tell the core which local models this PC can run.
                    await ws.send(json.dumps({"type": "models", "models": models or []}))
                    if runner:
                        await runner.request()
                elif message.get("type") == "revoked":
                    log.error("This worker was revoked on the website.")
                elif runner and message.get("type") == "jobs_available":
                    await runner.request()
                elif runner and message.get("type") == "job":
                    runner.answered()
                    runner.start(message)
                elif runner and message.get("type") == "no_job":
                    runner.answered()
                elif runner and message.get("type") == "job_cancel":
                    runner.cancel(message.get("job_id"))
        except ConnectionClosed:
            pass
        finally:
            beater.cancel()
            if runner and runner.busy:
                # The core fails the job when we drop; stop working on it.
                runner.cancelled.set()

        if ws.close_code == CLOSE_UNAUTHORIZED:
            raise Unauthorized()


async def run_forever(server: str, token: str, models: list | None = None, engine=None) -> None:
    url = websocket_url(server)
    backoff = 1
    while True:
        try:
            await session(url, token, models=models, engine=engine)
            backoff = 1  # a clean session resets the wait
            log.warning("Disconnected. Reconnecting...")
        except Unauthorized:
            raise
        except (OSError, InvalidHandshake, InvalidStatus) as err:
            log.warning("Cannot reach %s (%s). Retrying in %ss.", url, err, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF_SECONDS)
