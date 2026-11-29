import io

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

User = get_user_model()


def code_for(**options):
    out = io.StringIO()
    call_command("pairing_code", stdout=out, stderr=io.StringIO(), **options)
    return out.getvalue().strip()


@pytest.mark.django_db
class TestPairingCodeCommand:
    def test_only_account_needs_no_email_and_the_code_pairs(self):
        User.objects.create_user(email="demo@example.com", password="x", is_demo=True)
        user = User.objects.create_user(email="ana@example.com", password="x")
        code = code_for()

        res = APIClient().post(
            "/api/workers/pair/", {"code": code, "name": "Laptop", "os": "windows", "app_version": "0.1.0"},
            format="json",
        )
        assert res.status_code == 201
        assert user.workers.get().name == "Laptop"

    def test_email_picks_the_account(self):
        User.objects.create_user(email="ana@example.com", password="x")
        bob = User.objects.create_user(email="bob@example.com", password="x")
        code_for(email="BOB@example.com")
        assert bob.pairing_codes.count() == 1

    def test_several_accounts_need_an_email(self):
        User.objects.create_user(email="ana@example.com", password="x")
        User.objects.create_user(email="bob@example.com", password="x")
        with pytest.raises(CommandError, match="--email"):
            code_for()

    @pytest.mark.parametrize("email", [None, "nobody@example.com", "demo@example.com"])
    def test_no_usable_account(self, email):
        User.objects.create_user(email="demo@example.com", password="x", is_demo=True)
        with pytest.raises(CommandError, match="Sign up"):
            code_for(**({"email": email} if email else {}))
