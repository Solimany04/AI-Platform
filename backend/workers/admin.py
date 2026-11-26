from django.contrib import admin

from .models import PairingCode, Worker


@admin.register(Worker)
class WorkerAdmin(admin.ModelAdmin):
    list_display = ["name", "user", "os", "status", "last_seen_at", "created_at"]
    list_filter = ["status", "os"]
    exclude = ["token_hash"]


@admin.register(PairingCode)
class PairingCodeAdmin(admin.ModelAdmin):
    list_display = ["code", "user", "expires_at", "used_at"]
