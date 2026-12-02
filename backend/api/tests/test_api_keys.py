from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import MAX_ACTIVE_KEYS, ApiKey, hash_key

User = get_user_model()


@pytest.fixture
def user():
    return User.objects.create_user(email="dev@example.com", password="correct-horse-battery")


@pytest.fixture
def web(user):
    """A logged-in browser (session cookie)."""
    client = APIClient()
    client.force_login(user)
    return client


def bearer(raw_key):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_key}")
    return client


@pytest.mark.django_db
class TestManagingKeys:
    def test_create_shows_the_key_once_and_stores_only_a_hash(self, web, user):
        res = web.post("/api/api-keys/", {"name": "My script"}, format="json")

        assert res.status_code == 201
        raw_key = res.json()["key"]
        assert raw_key.startswith("aip_") and len(raw_key) > 40
        api_key = ApiKey.objects.get(user=user)
        assert api_key.key_hash == hash_key(raw_key)
        assert api_key.prefix == raw_key[:12] == res.json()["prefix"]
        # Listing never shows the key again.
        listed = web.get("/api/api-keys/").json()
        assert len(listed) == 1 and "key" not in listed[0]

    def test_name_is_required(self, web):
        assert web.post("/api/api-keys/", {"name": "   "}, format="json").status_code == 400

    def test_active_key_limit(self, web, user):
        for i in range(MAX_ACTIVE_KEYS):
            ApiKey.issue(user, f"key {i}")
        assert web.post("/api/api-keys/", {"name": "one more"}, format="json").status_code == 400
        ApiKey.objects.first().revoke()
        assert web.post("/api/api-keys/", {"name": "one more"}, format="json").status_code == 201

    def test_revoke(self, web, user):
        api_key, _ = ApiKey.issue(user, "old")
        res = web.post(f"/api/api-keys/{api_key.id}/revoke/")

        assert res.status_code == 200
        assert res.json()["revoked_at"] is not None

    def test_keys_are_private(self, web):
        other = User.objects.create_user(email="other@example.com", password="x-long-password")
        theirs, _ = ApiKey.issue(other, "theirs")

        assert web.get("/api/api-keys/").json() == []
        assert web.post(f"/api/api-keys/{theirs.id}/revoke/").status_code == 404

    def test_an_api_key_cannot_manage_keys(self, user):
        # A leaked key must not be able to mint more keys.
        _, raw_key = ApiKey.issue(user, "leaked")
        assert bearer(raw_key).get("/api/api-keys/").status_code == 403
        assert bearer(raw_key).post("/api/api-keys/", {"name": "x"}, format="json").status_code == 403

    def test_demo_account_cannot_make_keys(self):
        demo = User.objects.create_user(email="demo@example.com", password="try-the-demo", is_demo=True)
        client = APIClient()
        client.force_login(demo)
        assert client.post("/api/api-keys/", {"name": "x"}, format="json").status_code == 403


@pytest.mark.django_db
class TestBearerAuth:
    def test_valid_key_reaches_v1(self, user):
        _, raw_key = ApiKey.issue(user, "ci")
        res = bearer(raw_key).get("/api/v1/task-types/")

        assert res.status_code == 200
        assert any(t["slug"] == "quiz" for t in res.json())

    def test_no_credentials_is_401_with_bearer_challenge(self):
        res = APIClient().get("/api/v1/task-types/")

        assert res.status_code == 401
        assert res["WWW-Authenticate"] == "Bearer"

    def test_unknown_key_is_401(self):
        assert bearer("aip_not-a-real-key").get("/api/v1/task-types/").status_code == 401

    def test_revoked_key_is_401(self, user):
        api_key, raw_key = ApiKey.issue(user, "ci")
        api_key.revoke()
        assert bearer(raw_key).get("/api/v1/task-types/").status_code == 401

    def test_inactive_user_is_401(self, user):
        _, raw_key = ApiKey.issue(user, "ci")
        user.is_active = False
        user.save()
        assert bearer(raw_key).get("/api/v1/task-types/").status_code == 401

    def test_malformed_header_is_401(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer two parts")
        assert client.get("/api/v1/task-types/").status_code == 401

    def test_session_still_works_on_v1(self, web):
        assert web.get("/api/v1/task-types/").status_code == 200

    def test_last_used_is_recorded_at_most_once_a_minute(self, user):
        api_key, raw_key = ApiKey.issue(user, "ci")
        client = bearer(raw_key)

        client.get("/api/v1/task-types/")
        api_key.refresh_from_db()
        first = api_key.last_used_at
        assert first is not None

        client.get("/api/v1/task-types/")
        api_key.refresh_from_db()
        assert api_key.last_used_at == first  # no write within the minute

        ApiKey.objects.filter(pk=api_key.pk).update(last_used_at=first - timedelta(minutes=2))
        client.get("/api/v1/task-types/")
        api_key.refresh_from_db()
        assert api_key.last_used_at > first - timedelta(minutes=1)
        assert api_key.last_used_at <= timezone.now()
