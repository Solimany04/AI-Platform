import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_create_user_logs_in_with_email_and_hashes_password():
    user = User.objects.create_user(email="Ana@Example.com", password="s3cret-pass")

    assert user.email == "Ana@example.com"  # domain part is lowercased
    assert user.password != "s3cret-pass"
    assert user.check_password("s3cret-pass")
    assert not user.is_staff


@pytest.mark.django_db
def test_email_must_be_unique():
    from django.db import IntegrityError

    User.objects.create_user(email="ana@example.com", password="x")
    with pytest.raises(IntegrityError):
        User.objects.create_user(email="ana@example.com", password="y")


@pytest.mark.django_db
def test_create_superuser_sets_staff_flags():
    admin = User.objects.create_superuser(email="admin@example.com", password="x")
    assert admin.is_staff and admin.is_superuser
