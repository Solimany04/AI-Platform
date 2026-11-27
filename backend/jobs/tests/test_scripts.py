from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from jobs.inputs import check_script
from jobs.models import Script, TaskType

User = get_user_model()
SAMPLE = Path(__file__).resolve().parents[3] / "examples" / "quiz_script.py"
GOOD = "def run(text, llm):\n    return []\n"


@pytest.fixture
def user():
    return User.objects.create_user(email="ana@example.com", password="x")


@pytest.fixture
def web(user):
    client = APIClient()
    client.force_login(user)
    return client


def upload(client, code=GOOD, name="quiz.py", **extra):
    body = {"task_type": "quiz", "file": SimpleUploadedFile(name, code.encode()), **extra}
    return client.post("/api/scripts/", body, format="multipart")


class TestCheckScript:
    def test_good_script(self):
        assert check_script(GOOD) == []

    def test_sample_script_passes(self):
        assert check_script(SAMPLE.read_text()) == []

    @pytest.mark.parametrize(
        "code, problem",
        [
            ("def run(text:\n", "syntax error"),
            ("def main(text, llm):\n    pass\n", "needs a top-level function"),
            ("def run(text):\n    pass\n", "two arguments"),
            ("async def run(text, llm):\n    pass\n", "not async"),
            ("class A:\n    def run(self, text, llm):\n        pass\n", "needs a top-level function"),
        ],
    )
    def test_bad_scripts(self, code, problem):
        assert problem in check_script(code)[0]


@pytest.mark.django_db
class TestScriptApi:
    def test_quiz_task_type_is_seeded(self, web):
        res = web.get("/api/task-types/")
        assert [t["slug"] for t in res.json()] == ["quiz"]
        assert TaskType.objects.get(slug="quiz").requires_script

    def test_upload_makes_version_1_active(self, web):
        res = upload(web, notes="first try")
        assert res.status_code == 201
        body = res.json()
        assert body["version"] == 1 and body["is_active"] and body["code"] == GOOD
        assert len(body["sha256"]) == 64

    def test_new_upload_replaces_active_version(self, web, user):
        upload(web)
        upload(web)
        scripts = Script.objects.filter(user=user)
        assert [(s.version, s.is_active) for s in scripts] == [(2, True), (1, False)]

    def test_activate_older_version(self, web, user):
        first = upload(web).json()
        upload(web)
        res = web.post(f"/api/scripts/{first['id']}/activate/")
        assert res.status_code == 200
        assert Script.objects.get(user=user, is_active=True).version == 1

    def test_rejects_bad_script(self, web):
        res = upload(web, code="def main():\n    pass\n")
        assert res.status_code == 400
        assert "run(text, llm)" in res.json()["file"][0]

    def test_rejects_non_python_file(self, web):
        assert upload(web, name="quiz.txt").status_code == 400

    def test_list_hides_code_and_other_users(self, web):
        upload(web)
        other = APIClient()
        other.force_login(User.objects.create_user(email="bo@example.com", password="x"))
        upload(other)
        res = web.get("/api/scripts/")
        assert len(res.json()) == 1 and "code" not in res.json()[0]

    def test_cannot_read_someone_elses_script(self, web):
        other = APIClient()
        other.force_login(User.objects.create_user(email="bo@example.com", password="x"))
        script_id = upload(other).json()["id"]
        assert web.get(f"/api/scripts/{script_id}/").status_code == 404

    def test_needs_login(self):
        assert APIClient().get("/api/scripts/").status_code == 403
