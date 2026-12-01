"""
Points every Telegram bot at this server (D-28). start.bat runs this after
it opens the Cloudflare tunnel, because the tunnel's address is new on
every start. Without TELEGRAM_WEBHOOK_URL it removes the webhooks instead,
so linking a chat on the website (getUpdates) keeps working.
"""

from django.conf import settings
from django.core.management.base import BaseCommand

from destinations import inbox, telegram
from destinations.models import Destination


class Command(BaseCommand):
    help = "Register (or, with no tunnel, remove) the Telegram webhooks of every bot."

    def handle(self, *args, **options):
        if settings.TELEGRAM_WEBHOOK_URL:
            self.stdout.write(f"Pointing Telegram bots at {settings.TELEGRAM_WEBHOOK_URL} ...")
            results = inbox.register_all_webhooks(
                on_retry=lambda d, error: self.stdout.write(
                    f"{d.label}: Telegram said \"{error}\". Trying again in {inbox.WEBHOOK_RETRY_SECONDS} s."
                )
            )
            for destination, error in results:
                if error:
                    self.stderr.write(f"{destination.label}: could not set the webhook. {error}")
                else:
                    self.stdout.write(f"{destination.label}: takes /quiz messages.")
            if not results:
                self.stdout.write("No Telegram bots yet. Add one on the Destinations page.")
            return

        for destination in Destination.objects.filter(kind=Destination.Kind.TELEGRAM):
            if destination.config.get("webhook_secret"):
                try:
                    telegram.delete_webhook(destination.get_secret())
                except (telegram.TelegramError, ValueError) as err:
                    self.stderr.write(f"{destination.label}: could not remove the webhook. {err}")
        self.stdout.write("No tunnel address, so Telegram input is off this time.")
