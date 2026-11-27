"""
The live link between a paired PC worker and the core (D-14).

The worker opens ws(s)://<server>/ws/worker/ and sends its token in the
Authorization header. While the socket is open the worker is "online".
It sends a heartbeat every 30 seconds so we know it is still there.

Each worker joins a channel-layer group named after its id. Other parts
of Django (for example the revoke view) send messages to that group to
reach the open socket. Jobs will travel the same way in M3.
"""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.utils import timezone

from .models import LocalModel, Worker, hash_token

# Close codes in the 4000-4999 range are free for applications to use.
CLOSE_UNAUTHORIZED = 4001


def group_name(worker_id) -> str:
    return f"worker.{worker_id}"


def token_from_scope(scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name == b"authorization":
            scheme, _, token = value.decode().partition(" ")
            if scheme.lower() == "bearer" and token:
                return token
    return None


class WorkerConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        token = token_from_scope(self.scope)
        self.worker = await self.find_worker(token) if token else None
        if self.worker is None:
            # Accept first so the close code reaches the client; a refused
            # handshake would only show up there as a generic HTTP 403.
            await self.accept()
            await self.close(code=CLOSE_UNAUTHORIZED)
            return

        await self.channel_layer.group_add(group_name(self.worker.id), self.channel_name)
        await self.accept()
        await self.mark(Worker.Status.ONLINE)
        await self.send_json({"type": "welcome", "worker_id": str(self.worker.id), "name": self.worker.name})

    async def receive_json(self, content, **kwargs):
        kind = content.get("type")
        if kind == "heartbeat":
            await self.mark(Worker.Status.ONLINE)
            await self.send_json({"type": "heartbeat_ack"})
        elif kind == "models":
            await self.save_models(content.get("models") or [])

    async def disconnect(self, code):
        if getattr(self, "worker", None) is None:
            return
        await self.channel_layer.group_discard(group_name(self.worker.id), self.channel_name)
        await self.mark_offline_unless_revoked()

    # Handler for {"type": "worker.revoked"} sent to this worker's group.
    async def worker_revoked(self, event):
        await self.send_json({"type": "revoked"})
        await self.close(code=CLOSE_UNAUTHORIZED)

    # Database helpers. The ORM is synchronous, so each call runs in a
    # thread via database_sync_to_async.

    @database_sync_to_async
    def find_worker(self, token):
        return (
            Worker.objects.filter(token_hash=hash_token(token))
            .exclude(status=Worker.Status.REVOKED)
            .first()
        )

    @database_sync_to_async
    def mark(self, status):
        Worker.objects.filter(pk=self.worker.pk).exclude(status=Worker.Status.REVOKED).update(
            status=status, last_seen_at=timezone.now()
        )

    @database_sync_to_async
    def save_models(self, reported):
        """Replace what we know about this worker's models with its report."""
        names = []
        for item in reported[:20]:  # a worker has a handful at most
            if not isinstance(item, dict) or not item.get("name"):
                continue
            name = str(item["name"])[:200]
            names.append(name)
            LocalModel.objects.update_or_create(
                worker=self.worker,
                name=name,
                defaults={"runtime": str(item.get("runtime", ""))[:50], "is_available": bool(item.get("is_available", True))},
            )
        # Models the worker no longer reports stay listed but unavailable.
        LocalModel.objects.filter(worker=self.worker).exclude(name__in=names).update(is_available=False)

    @database_sync_to_async
    def mark_offline_unless_revoked(self):
        Worker.objects.filter(pk=self.worker.pk, status=Worker.Status.ONLINE).update(
            status=Worker.Status.OFFLINE, last_seen_at=timezone.now()
        )
