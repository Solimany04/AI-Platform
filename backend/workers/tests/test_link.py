from datetime import timedelta

import pytest
from channels.testing import WebsocketCommunicator
from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model
from django.utils import timezone

from config.asgi import application
from workers.models import Worker, hash_token

User = get_user_model()
TOKEN = "worker-secret-token"


@database_sync_to_async
def make_worker(status=Worker.Status.OFFLINE):
    user = User.objects.create_user(email="ana@example.com", password="x")
    return Worker.objects.create(
        user=user, name="laptop", os="linux", app_version="0.1.0", token_hash=hash_token(TOKEN), status=status
    )


@database_sync_to_async
def reload(worker):
    worker.refresh_from_db()
    return worker


def connect(token=TOKEN):
    headers = [(b"authorization", f"Bearer {token}".encode())] if token else []
    return WebsocketCommunicator(application, "/ws/worker/", headers=headers)


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
class TestWorkerSocket:
    async def test_valid_token_goes_online_then_offline(self):
        worker = await make_worker()
        ws = connect()
        connected, _ = await ws.connect()
        assert connected
        assert (await ws.receive_json_from())["type"] == "welcome"
        assert (await reload(worker)).status == "online"

        await ws.send_json_to({"type": "heartbeat"})
        assert (await ws.receive_json_from())["type"] == "heartbeat_ack"

        await ws.disconnect()
        assert (await reload(worker)).status == "offline"

    async def test_worker_reports_its_models(self):
        worker = await make_worker()
        ws = connect()
        await ws.connect()
        await ws.receive_json_from()  # welcome

        await ws.send_json_to(
            {"type": "models", "models": [{"name": "qwen2.5-1.5b", "runtime": "llama.cpp", "is_available": True}]}
        )
        await ws.send_json_to({"type": "heartbeat"})
        await ws.receive_json_from()  # the ack proves the models message was handled first

        @database_sync_to_async
        def models():
            return list(worker.local_models.values("name", "runtime", "is_available"))

        assert await models() == [{"name": "qwen2.5-1.5b", "runtime": "llama.cpp", "is_available": True}]

        # A later report without that model marks it unavailable.
        await ws.send_json_to({"type": "models", "models": []})
        await ws.send_json_to({"type": "heartbeat"})
        await ws.receive_json_from()
        assert (await models())[0]["is_available"] is False
        await ws.disconnect()

    @pytest.mark.parametrize("token", [None, "wrong-token"])
    async def test_missing_or_wrong_token_is_closed(self, token):
        await make_worker()
        ws = connect(token)
        await ws.connect()
        assert (await ws.receive_output())["code"] == 4001

    async def test_revoked_worker_cannot_connect(self):
        await make_worker(status=Worker.Status.REVOKED)
        ws = connect()
        await ws.connect()
        assert (await ws.receive_output())["code"] == 4001

    async def test_revoke_closes_open_socket(self):
        from asgiref.sync import sync_to_async
        from rest_framework.test import APIClient

        worker = await make_worker()
        ws = connect()
        await ws.connect()
        await ws.receive_json_from()  # welcome

        @sync_to_async
        def revoke():
            client = APIClient()
            client.force_login(worker.user)
            return client.post(f"/api/workers/{worker.id}/revoke/").status_code

        assert await revoke() == 200
        assert (await ws.receive_json_from())["type"] == "revoked"
        assert (await ws.receive_output())["code"] == 4001
        assert (await reload(worker)).status == "revoked"


@pytest.mark.django_db
def test_silent_online_worker_shows_offline():
    user = User.objects.create_user(email="ana@example.com", password="x")
    worker = Worker.objects.create(
        user=user, name="laptop", os="linux", app_version="0.1.0", token_hash="h",
        status=Worker.Status.ONLINE, last_seen_at=timezone.now() - timedelta(minutes=5),
    )
    assert worker.live_status == "offline"
