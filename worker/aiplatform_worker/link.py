"""
Keeps this PC connected to the core over WebSocket (D-14).

- Sends the token in the Authorization header when connecting.
- Sends a heartbeat every 30 seconds so the website shows "online".
- If the connection drops, waits and tries again: 1s, 2s, 4s ... up to 30s.
- If the server says the token is invalid or revoked (close code 4001),
  stops for good: the user has to pair again.
"""

import asyncio
import json
import logging

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus

log = logging.getLogger("aiplatform_worker")

HEARTBEAT_SECONDS = 30
MAX_BACKOFF_SECONDS = 30
CLOSE_UNAUTHORIZED = 4001


class Unauthorized(Exception):
    pass


def websocket_url(server: str) -> str:
    """http://host -> ws://host/ws/worker/, https -> wss."""
    if server.startswith("https://"):
        base = "wss://" + server[len("https://"):]
    elif server.startswith("http://"):
        base = "ws://" + server[len("http://"):]
    else:
        base = server
    return base.rstrip("/") + "/ws/worker/"


async def session(url: str, token: str, heartbeat: float = HEARTBEAT_SECONDS, models: list | None = None) -> None:
    """One connection, from open to close."""
    async with connect(url, additional_headers={"Authorization": f"Bearer {token}"}) as ws:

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
                elif message.get("type") == "revoked":
                    log.error("This worker was revoked on the website.")
        except ConnectionClosed:
            pass
        finally:
            beater.cancel()

        if ws.close_code == CLOSE_UNAUTHORIZED:
            raise Unauthorized()


async def run_forever(server: str, token: str, models: list | None = None) -> None:
    url = websocket_url(server)
    backoff = 1
    while True:
        try:
            await session(url, token, models=models)
            backoff = 1  # a clean session resets the wait
            log.warning("Disconnected. Reconnecting...")
        except Unauthorized:
            raise
        except (OSError, InvalidHandshake, InvalidStatus) as err:
            log.warning("Cannot reach %s (%s). Retrying in %ss.", url, err, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF_SECONDS)
