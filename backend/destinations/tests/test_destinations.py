import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from destinations import crypto, sender, tasks, telegram
from destinations.models import Delivery, Destination
from jobs import dispatch
from jobs.models import Script, TaskType
from workers.models import Worker, hash_token

User = get_user_model()
TOKEN = "123456789:" + "A" * 35
POLL = {"question": "2 + 2?", "options": ["3", "4"], "correct_option_id": 1}


class FakeTelegram:
    """Records calls instead of reaching api.telegram.org."""

    def __init__(self):
        self.calls = []
        self.updates = [
            {"message": {"chat": {"id": 42, "type": "private", "first_name": "Ana"}}},
            {"my_chat_member": {"chat": {"id": -100, "type": "supergroup", "title": "Study group"}}},
        ]
        self.fail_on = {}  # method -> TelegramError to raise once

    def __call__(self, token, method, payload=None, timeout=20):
        self.calls.append((method, payload))
        if method in self.fail_on:
            raise self.fail_on.pop(method)
        if token != TOKEN:
            raise telegram.TelegramError("Unauthorized", code=401)
        return {
            "getMe": {"id": 1, "username": "quiz_bot", "first_name": "Quiz Bot"},
            "getUpdates": self.updates,
        }.get(method, {"message_id": len(self.calls)})

    def sent_polls(self):
        return [p["question"] for m, p in self.calls if m == "sendPoll"]


@pytest.fixture(autouse=True)
def fake(monkeypatch, settings):
    fake = FakeTelegram()
    monkeypatch.setattr(telegram, "call", fake)
    monkeypatch.setattr(sender.time, "sleep", lambda seconds: None)
    return fake


@pytest.fixture
def user():
    return User.objects.create_user(email="ana@example.com", password="x")


@pytest.fixture
def web(user):
    client = APIClient()
    client.force_login(user)
    return client


def add_bot(web, chat_id=42):
    destination = web.post("/api/destinations/telegram/", {"token": TOKEN}, format="json").json()
    return web.post(f"/api/destinations/{destination['id']}/chat/", {"chat_id": chat_id}, format="json").json()


def test_encryption_round_trip():
    secret = crypto.encrypt(TOKEN)
    assert TOKEN not in secret and crypto.decrypt(secret) == TOKEN


@pytest.mark.django_db
class TestConnectTelegram:
    def test_add_bot_find_chat_and_choose_it(self, web, fake):
        res = web.post("/api/destinations/telegram/", {"token": TOKEN}, format="json")
        assert res.status_code == 201
        destination = res.json()
        assert destination["bot_username"] == "quiz_bot" and destination["label"] == "Quiz Bot"
        assert destination["is_active"] is False and "token" not in str(destination)
        stored = Destination.objects.get()
        assert TOKEN not in stored.secret_encrypted and stored.get_secret() == TOKEN

        chats = web.get(f"/api/destinations/{destination['id']}/chats/").json()
        assert chats == [
            {"id": 42, "type": "private", "title": "Ana"},
            {"id": -100, "type": "supergroup", "title": "Study group"},
        ]

        res = web.post(f"/api/destinations/{destination['id']}/chat/", {"chat_id": -100}, format="json")
        assert res.status_code == 200
        assert res.json()["is_active"] is True and res.json()["chat_title"] == "Study group"
        assert fake.calls[-1][0] == "sendMessage" and fake.calls[-1][1]["chat_id"] == -100

    def test_malformed_token_never_reaches_telegram(self, web, fake):
        assert web.post("/api/destinations/telegram/", {"token": "nope"}, format="json").status_code == 400
        assert fake.calls == []

    def test_token_telegram_rejects(self, web):
        res = web.post("/api/destinations/telegram/", {"token": "123456789:" + "B" * 35}, format="json")
        assert res.status_code == 400 and "Unauthorized" in res.json()["detail"]

    def test_unknown_chat_is_refused(self, web):
        destination = web.post("/api/destinations/telegram/", {"token": TOKEN}, format="json").json()
        res = web.post(f"/api/destinations/{destination['id']}/chat/", {"chat_id": 7}, format="json")
        assert res.status_code == 400

    def test_other_program_reading_updates(self, web, fake):
        destination = web.post("/api/destinations/telegram/", {"token": TOKEN}, format="json").json()
        fake.fail_on["getUpdates"] = telegram.TelegramError("Conflict", code=409)
        res = web.get(f"/api/destinations/{destination['id']}/chats/")
        assert res.status_code == 400 and "old bot" in res.json()["detail"]

    def test_destinations_are_private(self, web):
        destination = add_bot(web)
        other = APIClient()
        other.force_login(User.objects.create_user(email="bo@example.com", password="x"))
        assert other.get("/api/destinations/").json() == []
        assert other.delete(f"/api/destinations/{destination['id']}/").status_code == 404
        assert web.delete(f"/api/destinations/{destination['id']}/").status_code == 204


@pytest.mark.django_db
class TestDelivery:
    @pytest.fixture(autouse=True)
    def _on_commit(self, django_capture_on_commit_callbacks):
        # Tests run inside a transaction that never commits, so run
        # on_commit callbacks (which start the sending) right away.
        self.capture = django_capture_on_commit_callbacks

    def run_job(self, web, user, destination_ids, polls):
        Script.upload(user, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")
        job = web.post(
            "/api/jobs/", {"task_type": "quiz", "text": "Q?\nA) a\nB) b", "destinations": destination_ids},
            format="multipart",
        ).json()
        worker = Worker.objects.create(user=user, name="pc", os="linux", app_version="0.1", token_hash=hash_token("t"))
        dispatch.claim_next_job(worker)
        with self.capture(execute=True):
            dispatch.record_result(worker, job["id"], polls)
        return web.get(f"/api/jobs/{job['id']}/").json()

    def test_polls_are_sent_after_the_job_succeeds(self, web, user, fake):
        destination = add_bot(web)
        polls = [POLL, {**POLL, "question": "3 + 3?", "explanation": "Six."}]
        job = self.run_job(web, user, [destination["id"]], polls)
        assert job["status"] == "succeeded"
        assert job["deliveries"][0]["status"] == "sent" and job["deliveries"][0]["sent_count"] == 2
        assert fake.sent_polls() == ["2 + 2?", "3 + 3?"]
        payload = [p for m, p in fake.calls if m == "sendPoll"][1]
        assert payload == {
            "chat_id": 42, "question": "3 + 3?", "options": [{"text": "3"}, {"text": "4"}],
            "type": "quiz", "correct_option_id": 1, "is_anonymous": True, "explanation": "Six.",
        }
        assert "Sent 2 polls to Quiz Bot on Telegram." in [e["message"] for e in job["events"]]

    def test_no_destination_chosen_sends_nothing(self, web, user, fake):
        add_bot(web)
        job = self.run_job(web, user, [], [POLL])
        assert job["deliveries"] == [] and fake.sent_polls() == []

    def test_inactive_or_foreign_destination_is_refused(self, web, user):
        inactive = web.post("/api/destinations/telegram/", {"token": TOKEN}, format="json").json()
        Script.upload(user, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")
        res = web.post("/api/jobs/", {"task_type": "quiz", "text": "Q?", "destinations": [inactive["id"]]}, format="multipart")
        assert res.status_code == 400 and "destinations" in res.json()

    def test_failure_then_retry_resumes_without_duplicates(self, web, user, fake, monkeypatch):
        destination = add_bot(web)
        original = fake.__call__
        sent = {"n": 0}

        def flaky(token, method, payload=None, timeout=20):
            if method == "sendPoll":
                sent["n"] += 1
                if sent["n"] == 2:  # the second poll fails once
                    fake.calls.append((method, payload))
                    raise telegram.TelegramError("Bad Request: chat not found", code=400)
            return original(token, method, payload, timeout)

        monkeypatch.setattr(telegram, "call", flaky)
        polls = [POLL, {**POLL, "question": "B?"}, {**POLL, "question": "C?"}]
        job = self.run_job(web, user, [destination["id"]], polls)
        delivery = job["deliveries"][0]
        assert delivery["status"] == "failed" and delivery["sent_count"] == 1
        assert "chat not found" in delivery["last_error"]

        res = web.post(f"/api/deliveries/{delivery['id']}/retry/")
        assert res.status_code == 200 and res.json()["status"] == "sent" and res.json()["sent_count"] == 3
        # "2 + 2?" once, "B?" failed then sent, "C?" once.
        assert fake.sent_polls() == ["2 + 2?", "B?", "B?", "C?"]
        assert web.post(f"/api/deliveries/{delivery['id']}/retry/").status_code == 409

    def test_rate_limit_waits_and_retries(self, web, user, fake, monkeypatch):
        destination = add_bot(web)
        waits = []
        monkeypatch.setattr(sender.time, "sleep", waits.append)
        fake.fail_on["sendPoll"] = telegram.TelegramError("Too Many Requests", code=429, retry_after=7)
        job = self.run_job(web, user, [destination["id"]], [POLL])
        assert job["deliveries"][0]["status"] == "sent"
        assert 7 in waits

    # The queue (D-31): Telegram being unreachable is retried by Celery; a
    # refusal from Telegram is not.

    def unreachable_for(self, fake, monkeypatch, question, times):
        original = fake.__call__
        left = {"n": times}

        def flaky(token, method, payload=None, timeout=20):
            if method == "sendPoll" and payload["question"] == question and left["n"]:
                left["n"] -= 1
                fake.calls.append(("sendPoll-failed", payload))
                raise telegram.TelegramError("Cannot reach Telegram (timed out).")
            return original(token, method, payload, timeout)

        monkeypatch.setattr(telegram, "call", flaky)

    def queue_by_hand(self, monkeypatch):
        """Keep tasks out of the inline queue, so a test can run each attempt itself."""
        queued = []
        monkeypatch.setattr(sender, "enqueue", queued.append)
        return queued

    def test_unreachable_telegram_is_retried_and_resumes(self, web, user, fake, monkeypatch):
        destination = add_bot(web)
        queued = self.queue_by_hand(monkeypatch)
        self.unreachable_for(fake, monkeypatch, "B?", times=1)
        self.run_job(web, user, [destination["id"]], [POLL, {**POLL, "question": "B?"}])
        delivery = Delivery.objects.get(pk=queued[0])

        # In tests Celery runs the retry at once instead of after the backoff.
        result = tasks.deliver_task.apply(args=[str(delivery.id)], throw=False)

        assert result.state == "SUCCESS"
        delivery.refresh_from_db()
        assert delivery.status == "sent" and delivery.sent_count == 2
        assert [m for m, _ in fake.calls].count("sendPoll-failed") == 1
        assert fake.sent_polls() == ["2 + 2?", "B?"]  # the retry did not send poll 1 again

    def test_a_transient_error_hands_the_delivery_back(self, web, user, fake, monkeypatch):
        destination = add_bot(web)
        queued = self.queue_by_hand(monkeypatch)
        self.unreachable_for(fake, monkeypatch, "B?", times=1)
        self.run_job(web, user, [destination["id"]], [POLL, {**POLL, "question": "B?"}])

        with pytest.raises(sender.TransientDeliveryError):
            sender.deliver(queued[0], final_attempt=False)
        delivery = Delivery.objects.get(pk=queued[0])
        assert delivery.status == "pending" and delivery.sent_count == 1  # free for the retry to claim
        assert "Cannot reach Telegram" in delivery.last_error

    def test_the_last_retry_records_the_failure(self, web, user, fake, monkeypatch):
        destination = add_bot(web)
        queued = self.queue_by_hand(monkeypatch)
        self.unreachable_for(fake, monkeypatch, "2 + 2?", times=100)
        self.run_job(web, user, [destination["id"]], [POLL])

        result = tasks.deliver_task.apply(args=[str(queued[0])], retries=tasks.MAX_RETRIES)
        assert result.state == "SUCCESS"  # the task ended; the delivery records the failure
        delivery = Delivery.objects.get(pk=queued[0])
        assert delivery.status == "failed"
        assert "Cannot reach Telegram" in delivery.last_error

    def test_a_refusal_is_not_retried(self, web, user, fake, monkeypatch):
        destination = add_bot(web)
        fake.fail_on["sendPoll"] = telegram.TelegramError("Forbidden: bot was blocked by the user", code=403)
        job = self.run_job(web, user, [destination["id"]], [POLL])

        assert job["deliveries"][0]["status"] == "failed"
        assert [m for m, _ in fake.calls].count("sendPoll") == 1


def test_which_errors_are_worth_retrying():
    assert sender.is_transient(telegram.TelegramError("timed out"))
    assert sender.is_transient(telegram.TelegramError("Bad Gateway", code=502))
    assert not sender.is_transient(telegram.TelegramError("Bad Request", code=400))
    assert not sender.is_transient(telegram.TelegramError("Too Many Requests", code=429))


def test_pace_is_shared_through_the_cache(monkeypatch):
    """Two polls of one delivery keep Telegram's pace even from different processes."""
    waits = []
    monkeypatch.setattr(sender.time, "sleep", waits.append)
    sender._keep_pace("d1", 1.1)  # nothing sent yet: no wait
    sender._mark_sent("d1")
    sender._keep_pace("d1", 1.1)
    assert len(waits) == 1 and 0 < waits[0] <= 1.1


@pytest.mark.django_db
class TestPollsSentEarly:
    """Polls the script sends with llm.send_poll() go out before the job ends."""

    @pytest.fixture(autouse=True)
    def _on_commit(self, django_capture_on_commit_callbacks):
        self.capture = django_capture_on_commit_callbacks

    @pytest.fixture
    def running(self, web, user):
        destination = add_bot(web)
        Script.upload(user, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")
        job = web.post(
            "/api/jobs/", {"task_type": "quiz", "text": "Q?\nA) a\nB) b", "destinations": [destination["id"]]},
            format="multipart",
        ).json()
        worker = Worker.objects.create(user=user, name="pc", os="linux", app_version="0.1", token_hash=hash_token("t"))
        dispatch.claim_next_job(worker)
        return worker, job["id"]

    def send(self, worker, job_id, poll):
        with self.capture(execute=True):
            assert dispatch.record_poll(worker, job_id, poll)

    def finish(self, worker, job_id, output):
        with self.capture(execute=True):
            assert dispatch.record_result(worker, job_id, output)

    def test_each_poll_goes_out_when_ready(self, web, fake, running):
        worker, job_id = running
        self.send(worker, job_id, POLL)
        assert fake.sent_polls() == ["2 + 2?"]
        job = web.get(f"/api/jobs/{job_id}/").json()
        assert job["status"] == "running" and len(job["polls"]) == 1
        assert job["deliveries"][0]["status"] == "pending" and job["deliveries"][0]["sent_count"] == 1

        self.send(worker, job_id, {**POLL, "question": "B?"})
        assert fake.sent_polls() == ["2 + 2?", "B?"]

        self.finish(worker, job_id, [POLL, {**POLL, "question": "B?"}, {**POLL, "question": "C?"}])
        job = web.get(f"/api/jobs/{job_id}/").json()
        assert fake.sent_polls() == ["2 + 2?", "B?", "C?"]  # nothing twice
        assert job["status"] == "succeeded" and len(job["polls"]) == 3
        assert job["deliveries"][0]["status"] == "sent" and job["deliveries"][0]["sent_count"] == 3
        assert job["deliveries"][0]["attempts"] == 1

    def test_script_may_return_nothing_after_sending_all(self, web, fake, running):
        worker, job_id = running
        self.send(worker, job_id, POLL)
        self.finish(worker, job_id, [])
        job = web.get(f"/api/jobs/{job_id}/").json()
        assert job["status"] == "succeeded" and len(job["polls"]) == 1
        assert job["deliveries"][0]["status"] == "sent" and fake.sent_polls() == ["2 + 2?"]

    def test_different_final_list_keeps_the_sent_polls(self, web, running):
        worker, job_id = running
        self.send(worker, job_id, POLL)
        self.finish(worker, job_id, [{**POLL, "question": "Other?"}])
        job = web.get(f"/api/jobs/{job_id}/").json()
        assert [p["question"] for p in job["polls"]] == ["2 + 2?"]
        assert any("kept the sent ones" in e["message"] for e in job["events"])

    def test_bad_early_poll_is_skipped_with_a_warning(self, web, fake, running):
        worker, job_id = running
        self.send(worker, job_id, {**POLL, "options": ["only one"]})
        job = web.get(f"/api/jobs/{job_id}/").json()
        assert fake.sent_polls() == [] and job["status"] == "running"
        assert any(e["level"] == "warning" and "Poll 1" in e["message"] for e in job["events"])

    def test_job_failing_midway_keeps_sent_polls_and_stops_delivery(self, web, fake, running):
        worker, job_id = running
        self.send(worker, job_id, POLL)
        with self.capture(execute=True):
            dispatch.record_failure(worker, job_id, "Your script failed: boom")
        delivery = web.get(f"/api/jobs/{job_id}/").json()["deliveries"][0]
        assert delivery["status"] == "failed" and delivery["sent_count"] == 1
        assert "failed after 1 poll went out" in delivery["last_error"]

    def test_a_running_sender_is_not_started_twice(self, web, fake, running):
        worker, job_id = running
        delivery = Delivery.objects.get()
        Delivery.objects.filter(pk=delivery.pk).update(status=Delivery.Status.SENDING)
        self.send(worker, job_id, POLL)  # another thread "owns" it: this one must not send
        assert fake.sent_polls() == []
