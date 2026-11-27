"""
Creates or updates the admin login from two environment variables:
DJANGO_SUPERUSER_EMAIL and DJANGO_SUPERUSER_PASSWORD. Render's free plan
has no shell for `createsuperuser`, so the build runs this instead. With
either variable unset it does nothing.
"""

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create or update the superuser from DJANGO_SUPERUSER_EMAIL and DJANGO_SUPERUSER_PASSWORD."

    def handle(self, *args, **options):
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")
        if not email or not password:
            self.stdout.write("No admin login set; skipping.")
            return
        User = get_user_model()
        user, created = User.objects.get_or_create(email=User.objects.normalize_email(email))
        user.is_staff = user.is_superuser = True
        user.set_password(password)
        user.save()
        self.stdout.write(f"Admin {'created' if created else 'updated'}: {user.email}")
