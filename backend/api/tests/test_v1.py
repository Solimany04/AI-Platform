import threading
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from rest_framework.test import APIClient

from api import idempotency
from api.models import ApiKey, IdempotencyKey
from jobs.models import Job, Result, Script, TaskType

User = get_user_model()

QUESTIONS = "What is 2 + 2?\nA) 3\nB) 4\nAnswer: B\n\n\nCapital of Egypt?\n1- Cairo\n2- Giza\nAnswer: Cairo\n"


@pytest.fixture
def user():
    return User.objects.create_user(email="dev@example.com", password="correct-horse-battery")


@pytest.fixture
def script(user):
    return Script.upload(user, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")


@pytest.fixture
def api(user):
    _, raw_key = ApiKey.issue(user, "tests")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_key}")
    return client


def make_job(user, status=Job.Status.QUEUED, task_type="quiz"):
    return Job.objects.create(user=user, task_type=TaskType.objects.get(slug=task_type), status=status)


@pytest.mark.django_db
class TestSubmit:
    def test_json_submit_creates_an_api_job(self, api, script):
        res = api.post("/api/v1/jobs/", {"task_type": "quiz", "text": QUESTIONS}, format="json")

        assert res.status_code == 201
        body = res.json()
        assert body["source"] == "api"
        assert body["status"] == "queued"
        assert body["question_count"] == 2
        assert "from the API" in body["events"][0]["message"]

    def test_file_submit(self, api, script):
        res = api.post(
            "/api/v1/jobs/",
            {"task_type": "quiz", "file": SimpleUploadedFile("week1.txt", QUESTIONS.encode())},
            format="multipart",
        )
        assert res.status_code == 201
        assert res.json()["attachments"][0]["original_name"] == "week1.txt"

    def test_validation_errors_are_400(self, api, script):
        assert api.post("/api/v1/jobs/", {"task_type": "quiz"}, format="json").status_code == 400
        assert api.post("/api/v1/jobs/", {"task_type": "nope", "text": "x"}, format="json").status_code == 400

    def test_needs_auth(self):
        assert APIClient().post("/api/v1/jobs/", {}, format="json").status_code == 401


@pytest.mark.django_db
class TestIdempotency:
    def post(self, api, key, text=QUESTIONS):
        return api.post(
            "/api/v1/jobs/", {"task_type": "quiz", "text": text}, format="json", HTTP_IDEMPOTENCY_KEY=key
        )

    def test_retry_returns_the_same_job(self, api, script):
        first = self.post(api, "order-42")
        retry = self.post(api, "order-42")

        assert first.status_code == 201
        assert retry.status_code == 200
        assert retry["Idempotent-Replayed"] == "true"
        assert retry.json()["id"] == first.json()["id"]
        assert Job.objects.count() == 1

    def test_different_keys_make_different_jobs(self, api, script):
        self.post(api, "a")
        self.post(api, "b")
        assert Job.objects.count() == 2

    def test_same_key_different_body_is_422(self, api, script):
        self.post(api, "order-42")
        res = self.post(api, "order-42", text="Another question?\nA) x\nB) y\nAnswer: A")

        assert res.status_code == 422
        assert Job.objects.count() == 1

    def test_failed_validation_does_not_burn_the_key(self, api, user):
        # No script yet: refused, and nothing remembered.
        assert self.post(api, "k1").status_code == 400
        Script.upload(user, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")
        assert self.post(api, "k1").status_code == 201

    def test_keys_belong_to_one_user(self, api, script):
        self.post(api, "shared")
        other = User.objects.create_user(email="other@example.com", password="x-long-password")
        Script.upload(other, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")
        _, raw_key = ApiKey.issue(other, "theirs")
        other_api = APIClient()
        other_api.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_key}")

        assert self.post(other_api, "shared").status_code == 201
        assert Job.objects.count() == 2

    def test_expired_key_can_be_reused(self, api, script):
        self.post(api, "old")
        IdempotencyKey.objects.update(created_at=IdempotencyKey.objects.get().created_at - timedelta(hours=25))

        assert self.post(api, "old").status_code == 201
        assert Job.objects.count() == 2

    def test_overlong_key_is_400(self, api, script):
        assert self.post(api, "x" * 256).status_code == 400


@pytest.mark.django_db(transaction=True)
def test_concurrent_requests_with_one_key_make_one_job(user):
    """Two requests with the same key at the same moment: exactly one job."""
    # Transactional tests run after an earlier one emptied the tables, so the
    # seeded task type may be gone.
    quiz, _ = TaskType.objects.get_or_create(slug="quiz", defaults={"name": "Quiz", "requires_script": True})
    script = Script.upload(user, quiz, "def run(text, llm):\n    return []\n")
    barrier = threading.Barrier(2)
    outcomes = []

    def create_job():
        barrier.wait()  # both transactions are open before either inserts its key
        return Job.objects.create(user=user, task_type=script.task_type, script=script)

    def attempt():
        try:
            job, created = idempotency.create_once(user, "same-key", "same-body", create_job)
            outcomes.append((job.id, created))
        finally:
            connection.close()  # each thread has its own database connection

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    assert len(outcomes) == 2
    assert {job_id for job_id, _ in outcomes} == {Job.objects.get().id}  # one job, both see it
    assert sorted(created for _, created in outcomes) == [False, True]


@pytest.mark.django_db
class TestListing:
    def test_newest_first_with_cursor_pages(self, api, user):
        jobs = [make_job(user) for _ in range(5)]
        page1 = api.get("/api/v1/jobs/?page_size=2").json()

        assert [j["id"] for j in page1["results"]] == [str(jobs[4].id), str(jobs[3].id)]
        assert page1["previous"] is None
        page2 = api.get(page1["next"]).json()
        assert [j["id"] for j in page2["results"]] == [str(jobs[2].id), str(jobs[1].id)]

    def test_pages_stay_stable_when_new_jobs_arrive(self, api, user):
        jobs = [make_job(user) for _ in range(4)]
        page1 = api.get("/api/v1/jobs/?page_size=2").json()
        make_job(user)  # arrives between the two page requests
        page2 = api.get(page1["next"]).json()

        assert [j["id"] for j in page2["results"]] == [str(jobs[1].id), str(jobs[0].id)]

    def test_page_size_is_capped(self, api, user):
        for _ in range(3):
            make_job(user)
        assert len(api.get("/api/v1/jobs/?page_size=1000").json()["results"]) == 3  # max 100

    def test_filter_by_status(self, api, user):
        make_job(user)
        done = make_job(user, status=Job.Status.SUCCEEDED)
        body = api.get("/api/v1/jobs/?status=succeeded").json()
        assert [j["id"] for j in body["results"]] == [str(done.id)]

    def test_bad_status_filter_is_400(self, api):
        assert api.get("/api/v1/jobs/?status=finished").status_code == 400

    def test_filter_by_task_type(self, api, user):
        make_job(user)
        assert len(api.get("/api/v1/jobs/?task_type=quiz").json()["results"]) == 1
        assert api.get("/api/v1/jobs/?task_type=other").json()["results"] == []

    def test_only_your_jobs(self, api):
        other = User.objects.create_user(email="other@example.com", password="x-long-password")
        theirs = make_job(other)

        assert api.get("/api/v1/jobs/").json()["results"] == []
        assert api.get(f"/api/v1/jobs/{theirs.id}/").status_code == 404
        assert api.get(f"/api/v1/jobs/{theirs.id}/result/").status_code == 404
        assert api.post(f"/api/v1/jobs/{theirs.id}/cancel/").status_code == 404


@pytest.mark.django_db
class TestDetailResultCancel:
    def test_detail(self, api, user):
        job = make_job(user)
        assert api.get(f"/api/v1/jobs/{job.id}/").json()["id"] == str(job.id)

    def test_result_before_and_after(self, api, user):
        job = make_job(user)
        res = api.get(f"/api/v1/jobs/{job.id}/result/")
        assert res.status_code == 409
        assert res.json()["status"] == "queued"

        Result.objects.create(job=job, output=[{"question": "2 + 2?"}])
        job.status = Job.Status.SUCCEEDED
        job.save()
        body = api.get(f"/api/v1/jobs/{job.id}/result/").json()
        assert body["output"] == [{"question": "2 + 2?"}]
        assert body["task_type"] == "quiz"

    def test_cancel(self, api, user):
        job = make_job(user)
        res = api.post(f"/api/v1/jobs/{job.id}/cancel/")

        assert res.status_code == 200
        assert res.json()["status"] == "cancelled"
        assert api.post(f"/api/v1/jobs/{job.id}/cancel/").status_code == 409


@pytest.mark.django_db
class TestDocs:
    def test_schema_is_public_and_lists_only_v1(self):
        res = APIClient().get("/api/v1/schema/?format=json")

        assert res.status_code == 200
        paths = res.json()["paths"]
        assert "/api/v1/jobs/" in paths
        assert all(path.startswith("/api/v1/") for path in paths)
        assert res.json()["components"]["securitySchemes"]["ApiKey"]["scheme"] == "bearer"

    def test_swagger_page(self):
        assert APIClient().get("/api/v1/docs/").status_code == 200
