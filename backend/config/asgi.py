"""
ASGI entry point. Plain HTTP requests go to Django as usual. WebSocket
connections (the worker link, built in M2) will be routed here too.
"""

import os

from channels.routing import ProtocolTypeRouter
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# Build the Django app first, so models are ready before any
# WebSocket consumer module imports them.
django_asgi_app = get_asgi_application()

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        # "websocket": added in M2 for the worker link (D-14).
    }
)
