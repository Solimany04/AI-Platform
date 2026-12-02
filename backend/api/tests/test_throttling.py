import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from api.models import ApiKey
from api.throttling import ApiKeyJobCreateThrottle, ApiKeyRateThrottle
from jobs.models import Script, TaskType

User = get_user_model()
QUESTION = "What is 2 + 2?\nA) 3\nB) 4\nAnswer: B"


@pytest.fixture(autouse=True)
def low_limits(monkeypatch):
    cache.clear()  # the counts live in the cache
    monkeypatch.setitem(ApiKeyRateThrottle.THROTTLE_RATES, "api_key", "3/min")
    monkeypatch.setitem(ApiKeyJobCreateThrottle.THROTTLE_RATES, "api_job_create", "2/min")
    yield
    cache.clear()


@pytest.fixture
def user():
    return User.objects.create_user(email="dev@example.com", password="correct-horse-battery")


def client_for(user):
    _, raw_key = ApiKey.issue(user, "k")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw_key}")
    return client


@pytest.mark.django_db
class TestRateLimits:
    def test_over_the_limit_is_429_with_retry_after(self, user):
        api = client_for(user)
        codes = [api.get("/api/v1/task-types/").status_code for _ in range(4)]

        assert codes == [200, 200, 200, 429]
        res = api.get("/api/v1/task-types/")
        assert 0 < int(res["Retry-After"]) <= 60

    def test_each_key_has_its_own_count(self, user):
        first, second = client_for(user), client_for(user)
        for _ in range(3):
            first.get("/api/v1/jobs/")

        assert first.get("/api/v1/jobs/").status_code == 429
        assert second.get("/api/v1/jobs/").status_code == 200

    def test_creating_jobs_has_a_lower_limit(self, user):
        Script.upload(user, TaskType.objects.get(slug="quiz"), "def run(text, llm):\n    return []\n")
        api = client_for(user)
        codes = [
            api.post("/api/v1/jobs/", {"task_type": "quiz", "text": QUESTION}, format="json").status_code
            for _ in range(3)
        ]
        assert codes == [201, 201, 429]

    def test_unauthenticated_requests_are_401_not_counted(self):
        anonymous = APIClient()
        assert [anonymous.get("/api/v1/jobs/").status_code for _ in range(5)] == [401] * 5

    def test_the_website_is_not_limited(self, user):
        web = APIClient()
        web.force_login(user)
        assert all(web.get("/api/jobs/").status_code == 200 for _ in range(5))
