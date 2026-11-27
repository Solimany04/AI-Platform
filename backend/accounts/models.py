from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """Creates users with email as the login, instead of username."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)  # stores a hash, never the password
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("A superuser needs is_staff and is_superuser.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """
    Account that signs in to the website (Architecture tab, R-09).

    Keeps everything from Django's built-in user (password hashing,
    permissions, date_joined) but logs in with email. The username is an
    optional display name.
    """

    email = models.EmailField("email address", unique=True)
    username = models.CharField(max_length=150, blank=True)
    # The public demo account (D-24). It can look at everything it owns but
    # change nothing; see accounts/permissions.py.
    is_demo = models.BooleanField(default=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []  # asked by createsuperuser besides email and password

    objects = UserManager()

    def __str__(self):
        return self.email
