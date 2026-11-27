import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from jobs.models import Job, Script, TaskType

User = get_user_model()


@pytest.fixture(autouse=True)
def quiz_type():
    TaskType.objects.get_or_create(slug="quiz", defaults={"name": "Quiz", "requires_script": True})


@pytest.fixture
def demo():
    call_command("seed_demo")
    client = APIClient()
    assert client.post(
        "/api/auth/login/", {"email": settings.DEMO_EMAIL, "password": settings.DEMO_PASSWORD}, format="json"
    ).status_code == 200
    return client


@pytest.mark.django_db
class TestSeedDemo:
    def test_builds_a_finished_quiz_job(self):
        call_command("seed_demo")
        user = User.objects.get(email=settings.DEMO_EMAIL)
        assert user.is_demo and not user.is_staff
        job = user.jobs.get()
        assert job.status == Job.Status.SUCCEEDED
        assert len(job.result.output) == 5
        assert job.attachments.get().text().count("Answer") == 4
        assert user.scripts.get().is_active

    def test_running_again_resets_instead_of_adding(self):
        call_command("seed_demo")
        call_command("seed_demo")
        user = User.objects.get(email=settings.DEMO_EMAIL)
        assert user.jobs.count() == 1
        assert Script.objects.filter(user=user).count() == 1
        assert user.workers.count() == 1


@pytest.mark.django_db
class TestDemoIsReadOnly:
    def test_can_look_around(self, demo):
        assert demo.get("/api/auth/me/").json()["is_demo"] is True
        jobs = demo.get("/api/jobs/").json()
        assert len(jobs) == 1
        assert demo.get(f"/api/jobs/{jobs[0]['id']}/").json()["polls"]

    @pytest.mark.parametrize("path, body", [
        ("/api/jobs/", {"task_type": "quiz", "text": "Q?\nA) 1\nB) 2\nAnswer: A"}),
        ("/api/scripts/", {"task_type": "quiz", "code": "def run(text, llm):\n    return []\n"}),
        ("/api/workers/pairing-codes/", {}),
        ("/api/destinations/telegram/", {"token": "123456:" + "a" * 35}),
    ])
    def test_cannot_change_anything(self, demo, path, body):
        res = demo.post(path, body, format="json")
        assert res.status_code == 403
        assert "demo account" in res.json()["detail"]

    def test_can_log_out(self, demo):
        assert demo.post("/api/auth/logout/").status_code == 204

    def test_other_users_are_not_limited(self):
        client = APIClient()
        user = User.objects.create_user(email="ana@example.com", password="correct-horse-battery")
        client.force_authenticate(user)
        assert client.post("/api/workers/pairing-codes/").status_code == 201


@pytest.mark.django_db
class TestEnsureAdmin:
    def test_skips_without_env(self, monkeypatch):
        monkeypatch.delenv("DJANGO_SUPERUSER_EMAIL", raising=False)
        call_command("ensure_admin")
        assert not User.objects.filter(is_superuser=True).exists()

    def test_creates_then_updates(self, monkeypatch):
        monkeypatch.setenv("DJANGO_SUPERUSER_EMAIL", "owner@example.com")
        monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "first-password-1")
        call_command("ensure_admin")
        monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "second-password-2")
        call_command("ensure_admin")
        admin = User.objects.get(email="owner@example.com")
        assert admin.is_superuser and admin.check_password("second-password-2")


@pytest.mark.django_db
def test_pairing_code_names_the_public_server(settings):
    settings.PUBLIC_API_URL = "https://ai-platform-api.onrender.com"
    client = APIClient()
    client.force_authenticate(User.objects.create_user(email="ana@example.com", password="x"))
    assert client.post("/api/workers/pairing-codes/").json()["server"] == settings.PUBLIC_API_URL
