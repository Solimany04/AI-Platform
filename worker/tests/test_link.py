import asyncio
import json

import pytest
from websockets.asyncio.server import serve

from aiplatform_worker import link


def test_websocket_url():
    assert link.websocket_url("http://localhost:8000") == "ws://localhost:8000/ws/worker/"
    assert link.websocket_url("https://api.example.com/") == "wss://api.example.com/ws/worker/"


async def _run_server(handler):
    server = await serve(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    return server, f"ws://127.0.0.1:{port}/ws/worker/"


def test_sends_token_and_heartbeats():
    seen = {}

    async def handler(ws):
        seen["auth"] = ws.request.headers["Authorization"]
        await ws.send(json.dumps({"type": "welcome", "name": "laptop", "worker_id": "1"}))
        seen["models"] = json.loads(await ws.recv())
        seen["next"] = json.loads(await ws.recv())
        await ws.close()

    async def main():
        server, url = await _run_server(handler)
        async with server:
            await link.session(url, "tok", heartbeat=0.05, models=[{"name": "m", "runtime": "llama.cpp"}])

    asyncio.run(main())
    assert seen == {
        "auth": "Bearer tok",
        "models": {"type": "models", "models": [{"name": "m", "runtime": "llama.cpp"}]},
        "next": {"type": "heartbeat"},
    }


def test_unauthorized_close_stops_the_worker():
    async def handler(ws):
        await ws.close(code=4001)

    async def main():
        server, url = await _run_server(handler)
        async with server:
            with pytest.raises(link.Unauthorized):
                await link.run_forever(url.replace("/ws/worker/", "").replace("ws://", "http://"), "tok")

    asyncio.run(asyncio.wait_for(main(), timeout=5))
