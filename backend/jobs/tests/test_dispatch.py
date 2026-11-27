import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile

from jobs import dispatch
from jobs.models import Attachment, Job, Script, TaskType
from jobs.polls import InvalidOutput, clean_polls
from workers.models import LocalModel, Worker, hash_token

User = get_user_model()
POLL = {"question": "2 + 2?", "options": ["3", "4"], "correct_option_id": 1}


@pytest.fixture(autouse=True)
def media_in_tmp(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def user():
    return User.objects.create_user(email="ana@example.com", password="x")


@pytest.fixture
def worker(user):
    w = Worker.objects.create(user=user, name="laptop", os="linux", app_version="0.1.0", token_hash=hash_token("t"))
    LocalModel.objects.create(worker=w, name="qwen", runtime="llama.cpp")
    return w


def make_job(user, text="Q1?\nA) a\nB) b\n\nQ2?\nA) c\nB) d"):
    quiz = TaskType.objects.get(slug="quiz")
    script = Script.objects.filter(user=user, is_active=True).first() or Script.upload(
        user, quiz, "def run(text, llm):\n    return []\n"
    )
    job = Job.objects.create(user=user, task_type=quiz, script=script, params={"question_count": 2})
    Attachment.objects.create(
        job=job, kind="quiz_source", file=ContentFile(text.encode(), name="input.txt"),
        original_name="pasted.txt", size_bytes=len(text.encode()), sha256="x",
    )
    return job


class TestCleanPolls:
    def test_good_polls_are_trimmed(self):
        polls = clean_polls([{**POLL, "question": " 2 + 2? ", "explanation": ""}])
        assert polls == [POLL]

    @pytest.mark.parametrize(
        "output, problem",
        [
            ([], "non-empty list"),
            ("nope", "non-empty list"),
            ([{**POLL, "question": ""}], "Poll 1: question is missing"),
            ([{**POLL, "question": "x" * 301}], "301 characters"),
            ([{**POLL, "options": ["only one"]}], "2 to 10 options"),
            ([{**POLL, "options": ["a", "b" * 101]}], "longer than 100"),
            ([POLL, {**POLL, "correct_option_id": 2}], "Poll 2: correct_option_id"),
            ([{**POLL, "correct_option_id": True}], "correct_option_id"),
            ([{**POLL, "explanation": "e" * 201}], "explanation"),
        ],
    )
    def test_bad_output(self, output, problem):
        with pytest.raises(InvalidOutput, match=problem):
            clean_polls(output)


@pytest.mark.django_db
class TestDispatch:
    def test_claim_gives_oldest_queued_job_with_script_and_input(self, user, worker):
        first, second = make_job(user), make_job(user)
        message = dispatch.claim_next_job(worker)
        assert message["job_id"] == str(first.id)
        assert message["script"]["code"].startswith("def run")
        assert message["input"].startswith("Q1?")
        first.refresh_from_db()
        assert first.status == "running" and first.worker == worker and first.local_model.name == "qwen"
        assert first.events.last().message == "Started on laptop."
        assert dispatch.claim_next_job(worker)["job_id"] == str(second.id)
        assert dispatch.claim_next_job(worker) is None

    def test_never_claims_another_users_job(self, worker):
        make_job(User.objects.create_user(email="bo@example.com", password="x"))
        assert dispatch.claim_next_job(worker) is None

    def test_progress_and_result(self, user, worker):
        job = make_job(user)
        dispatch.claim_next_job(worker)
        assert dispatch.record_progress(worker, str(job.id), "Question 1 of 2", 50)
        assert dispatch.record_result(worker, str(job.id), [POLL, POLL])
        job.refresh_from_db()
        assert job.status == "succeeded" and job.finished_at
        assert job.result.output == [POLL, POLL]
        assert [e.message for e in job.events.all()][-2:] == ["Question 1 of 2", "Done: 2 polls ready."]

    def test_bad_output_fails_the_job(self, user, worker):
        job = make_job(user)
        dispatch.claim_next_job(worker)
        dispatch.record_result(worker, str(job.id), [{"question": "x"}])
        job.refresh_from_db()
        assert job.status == "failed"
        assert "Poll 1" in job.error_message

    def test_script_error_fails_the_job(self, user, worker):
        job = make_job(user)
        dispatch.claim_next_job(worker)
        dispatch.record_failure(worker, str(job.id), "ZeroDivisionError: division by zero")
        job.refresh_from_db()
        assert job.status == "failed" and "ZeroDivisionError" in job.error_message

    def test_updates_for_cancelled_or_foreign_jobs_are_refused(self, user, worker):
        job = make_job(user)
        dispatch.claim_next_job(worker)
        Job.objects.filter(pk=job.pk).update(status="cancelled")
        assert not dispatch.record_result(worker, str(job.id), [POLL])
        assert not dispatch.record_progress(worker, "not-a-uuid", "hi")
        other = Worker.objects.create(user=user, name="pc2", os="linux", app_version="0.1.0", token_hash=hash_token("u"))
        assert not dispatch.record_failure(other, str(job.id), "x")

    def test_disconnect_fails_running_jobs(self, user, worker):
        job = make_job(user)
        dispatch.claim_next_job(worker)
        dispatch.fail_running_jobs(worker, "Your PC disconnected.")
        job.refresh_from_db()
        assert job.status == "failed" and job.error_message == "Your PC disconnected."
