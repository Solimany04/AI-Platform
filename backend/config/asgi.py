"""
ASGI entry point. Plain HTTP requests go to Django as usual. WebSocket
connections go to Channels consumers (the worker link, D-14).
"""

import os

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# Build the Django app first, so models are ready before the consumer
# modules below import them.
django_asgi_app = get_asgi_application()

from workers.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        # Workers prove who they are with a token header, not a browser
        # cookie, so no session or Origin check is needed on this route.
        "websocket": URLRouter(websocket_urlpatterns),
    }
)
