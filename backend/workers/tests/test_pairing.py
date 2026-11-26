from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from workers.models import PairingCode, Worker, hash_token

User = get_user_model()


@pytest.fixture(autouse=True)
def clear_throttle():
    cache.clear()  # throttle counters live in the cache


@pytest.fixture
def user():
    return User.objects.create_user(email="ana@example.com", password="x")


@pytest.fixture
def web(user):
    client = APIClient()
    client.force_login(user)
    return client


def pair(code, **extra):
    body = {"code": code, "name": "Ana's laptop", "os": "linux", "app_version": "0.1.0", **extra}
    return APIClient().post("/api/workers/pair/", body, format="json")


@pytest.mark.django_db
class TestPairingCode:
    def test_logged_in_user_gets_a_code(self, web):
        res = web.post("/api/workers/pairing-codes/")
        assert res.status_code == 201
        code = res.json()["code"]
        assert len(code) == 9 and code[4] == "-"

    def test_needs_login(self):
        assert APIClient().post("/api/workers/pairing-codes/").status_code == 403


@pytest.mark.django_db
class TestPair:
    def test_code_creates_worker_and_returns_token_once(self, web, user):
        code = web.post("/api/workers/pairing-codes/").json()["code"]

        res = pair(code.lower())  # dash and case do not matter
        assert res.status_code == 201
        token = res.json()["token"]

        worker = Worker.objects.get(pk=res.json()["worker_id"])
        assert worker.user == user
        assert worker.status == "offline"
        assert worker.token_hash == hash_token(token)
        assert token not in worker.token_hash  # only the hash is stored

    def test_code_works_only_once(self, web):
        code = web.post("/api/workers/pairing-codes/").json()["code"]
        assert pair(code).status_code == 201
        assert pair(code).status_code == 400

    def test_expired_code_is_rejected(self, user):
        pairing = PairingCode.issue(user)
        pairing.expires_at = timezone.now() - timedelta(seconds=1)
        pairing.save()
        assert pair(pairing.code).status_code == 400

    def test_unknown_code_is_rejected(self):
        res = pair("AAAA-AAAA")
        assert res.status_code == 400
        assert "code" in res.json()

    def test_guessing_is_throttled(self):
        statuses = [pair("AAAA-AAAA").status_code for _ in range(11)]
        assert statuses[-1] == 429


@pytest.mark.django_db
class TestWorkerList:
    def test_lists_only_my_workers(self, web, user):
        other = User.objects.create_user(email="bob@example.com", password="x")
        pair(PairingCode.issue(user).code)
        pair(PairingCode.issue(other).code, name="Bob's PC")

        res = web.get("/api/workers/")
        assert [w["name"] for w in res.json()] == ["Ana's laptop"]

    def test_revoke(self, web, user):
        worker_id = pair(PairingCode.issue(user).code).json()["worker_id"]
        res = web.post(f"/api/workers/{worker_id}/revoke/")
        assert res.json()["status"] == "revoked"

    def test_cannot_revoke_someone_elses_worker(self, web):
        other = User.objects.create_user(email="bob@example.com", password="x")
        worker_id = pair(PairingCode.issue(other).code).json()["worker_id"]
        assert web.post(f"/api/workers/{worker_id}/revoke/").status_code == 404
