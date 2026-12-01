"""
The Cloudflare tunnel (D-28) puts this server on the internet so Telegram
can reach the webhook. Nothing else should be reachable that way: the
website, the admin and the rest of the API stay on this PC.
"""

from django.conf import settings
from django.http import HttpResponseNotFound

WEBHOOK_PREFIX = "/api/telegram/webhook/"


class TunnelOnlyServesWebhooks:
    def __init__(self, get_response):
        self.get_response = get_response
        url = settings.TELEGRAM_WEBHOOK_URL
        self.tunnel_host = url.split("://", 1)[-1].split("/", 1)[0].lower() if url else ""

    def __call__(self, request):
        host = request.META.get("HTTP_HOST", "").split(":", 1)[0].lower()
        if self.tunnel_host and host == self.tunnel_host and not request.path.startswith(WEBHOOK_PREFIX):
            return HttpResponseNotFound("Not found.")
        return self.get_response(request)
