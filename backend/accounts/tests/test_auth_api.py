import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

User = get_user_model()
PASSWORD = "correct-horse-battery"


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def user():
    return User.objects.create_user(email="ana@example.com", password=PASSWORD)


@pytest.mark.django_db
class TestSignup:
    def test_creates_account_and_logs_in(self, client):
        res = client.post(
            "/api/auth/signup/", {"email": "new@example.com", "password": PASSWORD}, format="json"
        )

        assert res.status_code == 201
        assert res.json()["email"] == "new@example.com"
        assert "password" not in res.json()
        assert client.get("/api/auth/me/").status_code == 200  # session cookie set

    def test_rejects_duplicate_email_in_any_case(self, client, user):
        res = client.post(
            "/api/auth/signup/", {"email": "ANA@example.com", "password": PASSWORD}, format="json"
        )
        assert res.status_code == 400
        assert "email" in res.json()

    def test_rejects_weak_password(self, client):
        res = client.post(
            "/api/auth/signup/", {"email": "new@example.com", "password": "12345678"}, format="json"
        )
        assert res.status_code == 400
        assert not User.objects.filter(email="new@example.com").exists()


@pytest.mark.django_db
class TestLogin:
    def test_logs_in_with_correct_password(self, client, user):
        res = client.post(
            "/api/auth/login/", {"email": "ana@example.com", "password": PASSWORD}, format="json"
        )
        assert res.status_code == 200
        assert res.json()["email"] == "ana@example.com"
        assert client.get("/api/auth/me/").status_code == 200

    def test_wrong_password_gives_generic_error(self, client, user):
        res = client.post(
            "/api/auth/login/", {"email": "ana@example.com", "password": "wrong"}, format="json"
        )
        assert res.status_code == 400
        assert res.json() == {"non_field_errors": ["Email or password is incorrect."]}

    def test_inactive_user_cannot_log_in(self, client, user):
        user.is_active = False
        user.save()
        res = client.post(
            "/api/auth/login/", {"email": "ana@example.com", "password": PASSWORD}, format="json"
        )
        assert res.status_code == 400


@pytest.mark.django_db
class TestSession:
    def test_me_requires_login(self, client):
        assert client.get("/api/auth/me/").status_code == 403

    def test_logout_ends_the_session(self, client, user):
        client.force_login(user)
        assert client.post("/api/auth/logout/").status_code == 204
        assert client.get("/api/auth/me/").status_code == 403


@pytest.mark.django_db
class TestCsrf:
    """The real browser flow: get the cookie, then send it back as a header."""

    def test_login_without_csrf_token_is_rejected(self, user):
        client = APIClient(enforce_csrf_checks=True)
        res = client.post(
            "/api/auth/login/", {"email": "ana@example.com", "password": PASSWORD}, format="json"
        )
        assert res.status_code == 403

    def test_login_with_csrf_token_works(self, user):
        client = APIClient(enforce_csrf_checks=True)
        assert client.get("/api/auth/csrf/").status_code == 204
        token = client.cookies["csrftoken"].value

        res = client.post(
            "/api/auth/login/",
            {"email": "ana@example.com", "password": PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        assert res.status_code == 200
