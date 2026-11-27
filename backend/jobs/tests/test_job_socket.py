"""The job messages over a real WebSocket, end to end inside Django."""

import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from config.asgi import application
from jobs.models import Job, Script, TaskType
from workers.models import Worker, hash_token

User = get_user_model()
TOKEN = "worker-secret-token"
POLL = {"question": "2 + 2?", "options": ["3", "4"], "correct_option_id": 1}


@pytest.fixture(autouse=True)
def media_in_tmp(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@database_sync_to_async
def setup_user():
    user = User.objects.create_user(email="ana@example.com", password="x")
    Worker.objects.create(user=user, name="laptop", os="linux", app_version="0.1.0", token_hash=hash_token(TOKEN))
    # Transaction tests empty the database between tests, which removes the
    # quiz row the migration created, so make sure it exists.
    quiz, _ = TaskType.objects.get_or_create(slug="quiz", defaults={"name": "Quiz", "requires_script": True})
    Script.upload(user, quiz, "def run(text, llm):\n    return []\n")
    web = APIClient()
    web.force_login(user)
    return web


@database_sync_to_async
def submit(web, text="Q1?\nA) a\nB) b"):
    return web.post("/api/jobs/", {"task_type": "quiz", "text": text}, format="multipart").json()


@database_sync_to_async
def cancel(web, job_id):
    return web.post(f"/api/jobs/{job_id}/cancel/").json()


@database_sync_to_async
def job_status(job_id):
    return Job.objects.get(pk=job_id).status


async def open_socket():
    ws = WebsocketCommunicator(application, "/ws/worker/", headers=[(b"authorization", f"Bearer {TOKEN}".encode())])
    await ws.connect()
    assert (await ws.receive_json_from())["type"] == "welcome"
    return ws


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
class TestJobSocket:
    async def test_full_run(self):
        web = await setup_user()
        ws = await open_socket()

        await ws.send_json_to({"type": "job_request"})
        assert (await ws.receive_json_from())["type"] == "no_job"

        job = await submit(web)
        assert (await ws.receive_json_from())["type"] == "jobs_available"

        await ws.send_json_to({"type": "job_request"})
        message = await ws.receive_json_from()
        assert message["type"] == "job" and message["job_id"] == job["id"]
        assert message["input"] == "Q1?\nA) a\nB) b" and message["script"]["version"] == 1

        await ws.send_json_to({"type": "job_progress", "job_id": job["id"], "message": "Question 1 of 1", "progress_pct": 100})
        await ws.send_json_to({"type": "job_result", "job_id": job["id"], "output": [POLL]})
        await ws.send_json_to({"type": "heartbeat"})
        assert (await ws.receive_json_from())["type"] == "heartbeat_ack"  # earlier messages are handled

        detail = await database_sync_to_async(lambda: web.get(f"/api/jobs/{job['id']}/").json())()
        assert detail["status"] == "succeeded"
        assert detail["polls"] == [POLL]
        assert detail["worker_name"] == "laptop"
        await ws.disconnect()

    async def test_cancel_reaches_the_worker(self):
        web = await setup_user()
        ws = await open_socket()
        job = await submit(web)
        await ws.receive_json_from()  # jobs_available
        await ws.send_json_to({"type": "job_request"})
        await ws.receive_json_from()  # the job

        await cancel(web, job["id"])
        assert await ws.receive_json_from() == {"type": "job_cancel", "job_id": job["id"]}

        # A late result is refused, and the worker is told again to stop.
        await ws.send_json_to({"type": "job_result", "job_id": job["id"], "output": [POLL]})
        assert (await ws.receive_json_from())["type"] == "job_cancel"
        assert await job_status(job["id"]) == "cancelled"
        await ws.disconnect()

    async def test_disconnect_mid_job_fails_it(self):
        web = await setup_user()
        ws = await open_socket()
        job = await submit(web)
        await ws.receive_json_from()
        await ws.send_json_to({"type": "job_request"})
        await ws.receive_json_from()
        await ws.disconnect()
        assert await job_status(job["id"]) == "failed"
