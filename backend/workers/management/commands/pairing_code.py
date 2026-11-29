"""
Prints a one-time pairing code for an account, for a worker on the same
machine as the server (start.bat uses it to link your PC automatically).

It is the same code the website's "Add a worker" button makes, so the
worker still pairs through the normal API and gets its own token. Only
someone who can run commands on the server can use this.

    python manage.py pairing_code                    # the only account
    python manage.py pairing_code --email you@x.com  # a chosen account

Only the code goes to stdout, so scripts can read it.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from workers.models import PairingCode


class Command(BaseCommand):
    help = "Print a one-time pairing code for an account (for a worker on this machine)."

    def add_arguments(self, parser):
        parser.add_argument("--email", help="account email; may be left out when there is only one account")

    def handle(self, *args, **options):
        users = get_user_model().objects.filter(is_demo=False, is_active=True)
        email = (options["email"] or "").strip()
        if email:
            user = users.filter(email__iexact=email).first()
            if user is None:
                raise CommandError(f"No account with the email {email}. Sign up on the website first.")
        else:
            count = users.count()
            if count == 0:
                raise CommandError("No account yet. Sign up on the website first.")
            if count > 1:
                raise CommandError("There are several accounts. Say which one with --email.")
            user = users.get()

        pairing = PairingCode.issue(user)
        self.stderr.write(f"Pairing code for {user.email}:")
        self.stdout.write(pairing.display_code)
