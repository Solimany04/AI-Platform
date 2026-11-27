import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from jobs.inputs import split_questions
from jobs.models import Job, Script, TaskType

User = get_user_model()

QUESTIONS = "What is 2 + 2?\nA) 3\nB) 4\nAnswer: B\n\n\nCapital of Egypt?\n1- Cairo\n2- Giza\nAnswer: Cairo\n"


@pytest.fixture(autouse=True)
def media_in_tmp(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def user():
    return User.objects.create_user(email="ana@example.com", password="x")


@pytest.fixture
def web(user):
    client = APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def script(user):
    return Script.upload(user, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")


def submit(client, **body):
    return client.post("/api/jobs/", {"task_type": "quiz", **body}, format="multipart")


def test_split_questions():
    assert len(split_questions(QUESTIONS)) == 2
    assert split_questions("one\r\n\r\ntwo") == ["one", "two"]
    assert split_questions("  \n\n ") == []


@pytest.mark.django_db
class TestSubmit:
    def test_pasted_text_creates_queued_job(self, web, script):
        res = submit(web, text=QUESTIONS)
        assert res.status_code == 201
        body = res.json()
        assert body["status"] == "queued"
        assert body["question_count"] == 2
        assert body["script_version"] == 1
        assert body["attachments"] == [{"kind": "quiz_source", "original_name": "pasted.txt", "size_bytes": len(QUESTIONS.encode())}]
        assert "2 questions" in body["events"][0]["message"]
        job = Job.objects.get(pk=body["id"])
        assert job.attachments.get().file.read().decode() == QUESTIONS

    def test_txt_file_upload(self, web, script):
        res = submit(web, file=SimpleUploadedFile("week1.txt", QUESTIONS.encode()))
        assert res.status_code == 201
        assert res.json()["attachments"][0]["original_name"] == "week1.txt"

    def test_job_keeps_the_script_version_it_was_submitted_with(self, web, user, script):
        job_id = submit(web, text=QUESTIONS).json()["id"]
        Script.upload(user, script.task_type, "def run(text, llm):\n    return [1]\n")
        assert Job.objects.get(pk=job_id).script == script

    def test_refused_without_a_script(self, web):
        res = submit(web, text=QUESTIONS)
        assert res.status_code == 400
        assert "Upload a Quiz script first" in res.json()["non_field_errors"][0]

    def test_needs_text_or_file_not_both(self, web, script):
        assert submit(web).status_code == 400
        both = submit(web, text=QUESTIONS, file=SimpleUploadedFile("q.txt", QUESTIONS.encode()))
        assert both.status_code == 400

    def test_rejects_non_txt_file(self, web, script):
        assert submit(web, file=SimpleUploadedFile("q.pdf", b"%PDF")).status_code == 400

    def test_rejects_non_utf8_file(self, web, script):
        assert submit(web, file=SimpleUploadedFile("q.txt", "سؤال".encode("cp1256"))).status_code == 400


@pytest.mark.django_db
class TestJobList:
    def test_list_and_detail_are_private(self, web, script):
        job_id = submit(web, text=QUESTIONS).json()["id"]
        other = APIClient()
        other.force_login(User.objects.create_user(email="bo@example.com", password="x"))
        assert other.get("/api/jobs/").json() == []
        assert other.get(f"/api/jobs/{job_id}/").status_code == 404
        assert web.get(f"/api/jobs/{job_id}/").json()["id"] == job_id
        assert len(web.get("/api/jobs/").json()) == 1


@pytest.mark.django_db
class TestCancel:
    def test_cancel_a_queued_job(self, web, script):
        job_id = submit(web, text=QUESTIONS).json()["id"]
        res = web.post(f"/api/jobs/{job_id}/cancel/")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "cancelled" and body["finished_at"]
        assert body["events"][-1]["message"] == "Cancelled by you."

    def test_cannot_cancel_twice(self, web, script):
        job_id = submit(web, text=QUESTIONS).json()["id"]
        web.post(f"/api/jobs/{job_id}/cancel/")
        assert web.post(f"/api/jobs/{job_id}/cancel/").status_code == 409
