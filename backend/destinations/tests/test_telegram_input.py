"""Telegram as a job input: /quiz and .txt files sent to a user's bot (D-27, D-28)."""

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from destinations import inbox, sender, telegram
from destinations.models import Delivery, Destination, TelegramChat
from jobs import dispatch
from jobs.models import Job, Script, TaskType
from workers.models import Worker, hash_token

from .test_destinations import POLL, TOKEN, FakeTelegram, User

TUNNEL = "https://quiet-river-bold-sun.trycloudflare.com"
QUESTIONS = "What is 2 + 2?\nA) 3\nB) 4\nAnswer: B\n\nCapital of Egypt?\nA) Giza\nB) Cairo\nAnswer: B"
STRANGER = {"id": 777, "is_bot": False, "first_name": "Sam", "username": "sam"}
PRIVATE = {"id": 777, "type": "private", "first_name": "Sam"}
GROUP = {"id": -500, "type": "supergroup", "title": "Class 3B"}


class FakeTelegramWithFiles(FakeTelegram):
    def __call__(self, token, method, payload=None, timeout=20):
        if method == "getFile":
            self.calls.append((method, payload))
            return {"file_id": payload["file_id"], "file_size": 120, "file_path": "documents/file_1.txt"}
        return super().__call__(token, method, payload, timeout)

    def replies(self):
        return [p["text"] for m, p in self.calls if m == "sendMessage"]


@pytest.fixture(autouse=True)
def fake(monkeypatch, settings):
    settings.DELIVERY_INLINE = True
    settings.TELEGRAM_WEBHOOK_URL = TUNNEL
    fake = FakeTelegramWithFiles()
    monkeypatch.setattr(telegram, "call", fake)
    monkeypatch.setattr(telegram, "fetch", lambda url, max_bytes: QUESTIONS.encode())
    monkeypatch.setattr(sender.time, "sleep", lambda seconds: None)
    return fake


@pytest.fixture
def owner():
    return User.objects.create_user(email="ana@example.com", password="x")


@pytest.fixture
def web(owner):
    client = APIClient()
    client.force_login(owner)
    return client


@pytest.fixture
def bot(web, owner):
    """The owner's bot, added on the website; adding it sets the webhook."""
    Script.upload(owner, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")
    destination_id = web.post("/api/destinations/telegram/", {"token": TOKEN}, format="json").json()["id"]
    return Destination.objects.get(pk=destination_id)


class Telegram:
    """Posts updates to the webhook the way Telegram does: no login, a secret header."""

    def __init__(self, bot):
        self.bot = bot
        self.client = APIClient(enforce_csrf_checks=True)
        self.update_id = 0

    def post(self, update, secret=None):
        self.update_id += 1
        update = {"update_id": self.update_id, **update}
        self.bot.refresh_from_db()
        return self.client.post(
            f"/api/telegram/webhook/{self.bot.id}/", update, format="json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=self.bot.config["webhook_secret"] if secret is None else secret,
        )

    def say(self, text, chat=PRIVATE):
        return self.post({"message": {"message_id": self.update_id + 10, "from": STRANGER, "chat": chat, "text": text}})

    def send_file(self, name, caption=None, chat=PRIVATE):
        message = {"message_id": 99, "from": STRANGER, "chat": chat,
                   "document": {"file_id": "f1", "file_name": name, "file_size": 120}}
        if caption:
            message["caption"] = caption
        return self.post({"message": message})


@pytest.fixture
def tg(bot):
    return Telegram(bot)


def online_worker(owner):
    return Worker.objects.create(user=owner, name="pc", os="linux", app_version="0.1",
                                 token_hash=hash_token("t"), status=Worker.Status.ONLINE)


@pytest.mark.django_db
class TestWebhook:
    def test_adding_a_bot_sets_its_webhook(self, bot, fake):
        method, payload = [c for c in fake.calls if c[0] == "setWebhook"][0]
        assert payload["url"] == f"{TUNNEL}/api/telegram/webhook/{bot.id}/"
        assert payload["secret_token"] == bot.config["webhook_secret"] and len(payload["secret_token"]) >= 32
        assert "message" in payload["allowed_updates"]

    def test_wrong_secret_or_unknown_bot_is_refused(self, tg, bot):
        assert tg.post({"message": {}}, secret="guess").status_code == 403
        unknown = "/api/telegram/webhook/00000000-0000-0000-0000-000000000000/"
        assert tg.client.post(unknown, {}, format="json").status_code == 404

    def test_help(self, tg, fake):
        assert tg.say("/start").status_code == 200
        assert "/quiz" in fake.replies()[-1]

    def test_the_same_update_twice_makes_one_job(self, tg):
        tg.say("/quiz " + QUESTIONS)
        tg.update_id -= 1  # Telegram sends the same update again
        tg.say("/quiz " + QUESTIONS)
        assert Job.objects.count() == 1

    def test_a_broken_update_still_answers_ok(self, tg, monkeypatch):
        monkeypatch.setattr(inbox, "handle_update", lambda *a: 1 / 0)
        assert tg.say("/help").status_code == 200  # otherwise Telegram retries forever


@pytest.mark.django_db
class TestQuizFromTelegram:
    def test_quiz_text_makes_a_queued_job(self, tg, fake, owner, bot):
        tg.say("/quiz\n" + QUESTIONS)
        job = Job.objects.get()
        assert job.user == owner and job.source == Job.Source.TELEGRAM and job.reply_chat_id == 777
        assert job.params == {"question_count": 2, "reply_chat_title": "Sam", "telegram_from": "sam"}
        assert job.attachments.get().text() == QUESTIONS
        assert Delivery.objects.get(job=job).destination == bot
        assert fake.replies()[-1] == inbox.QUEUED_TEXT  # no worker connected
        assert job.events.first().message.startswith("Queued from Telegram with 2 questions")
        assert TelegramChat.objects.get(destination=bot).title == "Sam"

    def test_with_a_worker_online(self, tg, fake, owner):
        online_worker(owner)
        tg.say("/quiz " + QUESTIONS)
        assert fake.replies()[-1] == "Got it, 2 questions. Working on it."

    def test_txt_file(self, tg, fake):
        tg.send_file("week1.txt")
        job = Job.objects.get()
        assert job.attachments.get().original_name == "week1.txt" and job.params["question_count"] == 2
        assert ("getFile", {"file_id": "f1"}) in fake.calls

    def test_other_files_are_refused(self, tg, fake):
        tg.send_file("week1.pdf")
        assert not Job.objects.exists() and fake.replies()[-1] == inbox.NOT_TXT_TEXT

    def test_quiz_without_questions(self, tg, fake):
        tg.say("/quiz")
        assert not Job.objects.exists() and fake.replies()[-1] == inbox.NO_QUESTIONS_TEXT

    def test_owner_without_a_script(self, tg, fake, owner):
        Script.objects.filter(user=owner).update(is_active=False)
        tg.say("/quiz " + QUESTIONS)
        assert not Job.objects.exists() and fake.replies()[-1] == inbox.NO_SCRIPT_TEXT

    def test_groups(self, tg, fake):
        tg.say("hello everyone", chat=GROUP)
        tg.say("/quiz@some_other_bot " + QUESTIONS, chat=GROUP)
        assert not Job.objects.exists() and fake.replies() == []  # quiet about chatter
        tg.say("/quiz@quiz_bot " + QUESTIONS, chat=GROUP)
        assert Job.objects.get().reply_chat_id == -500


@pytest.mark.django_db
class TestRepliesToTheChat:
    @pytest.fixture(autouse=True)
    def _on_commit(self, django_capture_on_commit_callbacks):
        self.capture = django_capture_on_commit_callbacks

    @pytest.fixture
    def running(self, tg, owner):
        tg.say("/quiz " + QUESTIONS)
        worker = online_worker(owner)
        dispatch.claim_next_job(worker)
        return worker, str(Job.objects.get().id)

    def test_polls_go_back_to_the_chat_that_asked(self, web, fake, running):
        worker, job_id = running
        with self.capture(execute=True):
            dispatch.record_poll(worker, job_id, POLL)
            dispatch.record_result(worker, job_id, [])
        assert [p["chat_id"] for m, p in fake.calls if m == "sendPoll"] == [777]
        delivery = web.get(f"/api/jobs/{job_id}/").json()["deliveries"][0]
        assert delivery["status"] == "sent" and delivery["chat_title"] == "Sam"

    def test_a_failed_job_says_so_once(self, fake, running):
        worker, job_id = running
        with self.capture(execute=True):
            dispatch.record_failure(worker, job_id, "Your script failed: ZeroDivisionError\n  line 2")
        failures = [t for t in fake.replies() if t.startswith("Sorry")]
        assert failures == ["Sorry, this quiz failed: Your script failed: ZeroDivisionError"]


@pytest.mark.django_db
class TestLinkingAndSetup:
    def test_chats_seen_by_the_webhook_can_be_chosen(self, web, tg, fake, bot):
        tg.say("hi", chat=GROUP)
        fake.fail_on["getUpdates"] = telegram.TelegramError("Conflict: webhook is active", code=409)
        chats = web.get(f"/api/destinations/{bot.id}/chats/").json()
        assert {"id": -500, "type": "supergroup", "title": "Class 3B"} in chats
        fake.fail_on["getUpdates"] = telegram.TelegramError("Conflict: webhook is active", code=409)
        res = web.post(f"/api/destinations/{bot.id}/chat/", {"chat_id": -500}, format="json")
        assert res.status_code == 200 and res.json()["chat_title"] == "Class 3B"

    def test_deleting_a_bot_removes_its_webhook(self, web, fake, bot):
        assert web.delete(f"/api/destinations/{bot.id}/").status_code == 204
        assert fake.calls[-1][0] == "deleteWebhook"

    def test_start_command_registers_every_bot(self, bot, fake, settings, capsys):
        fake.calls.clear()
        call_command("telegram_webhooks")
        assert [m for m, p in fake.calls] == ["setWebhook"] and "takes /quiz" in capsys.readouterr().out
        settings.TELEGRAM_WEBHOOK_URL = ""
        call_command("telegram_webhooks")
        assert fake.calls[-1][0] == "deleteWebhook"


@pytest.mark.django_db
def test_the_tunnel_only_reaches_the_webhook(tg, settings):
    settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, "quiet-river-bold-sun.trycloudflare.com"]
    tunnel = APIClient(HTTP_HOST="quiet-river-bold-sun.trycloudflare.com")
    assert tunnel.get("/api/health/").status_code == 404
    assert tunnel.get("/admin/").status_code == 404
    tg.client = tunnel
    assert tg.say("/help").status_code == 200


@pytest.mark.django_db
def test_a_new_tunnel_address_is_retried(bot, fake, monkeypatch):
    unknown = telegram.TelegramError("Bad Request: bad webhook: Failed to resolve host", code=400)
    fake.calls.clear()
    fake.fail_on["setWebhook"] = unknown  # refused once, then fine
    waits = []
    results = inbox.register_all_webhooks(wait=waits.append)
    assert results == [(bot, None)] and waits == [inbox.WEBHOOK_RETRY_SECONDS]
    assert [m for m, p in fake.calls] == ["setWebhook", "setWebhook"]
