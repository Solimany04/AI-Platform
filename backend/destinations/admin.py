from django.contrib import admin

from .models import Delivery, Destination


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = ["label", "kind", "user", "is_active", "created_at"]
    exclude = ["secret_encrypted"]


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ["job", "destination", "status", "sent_count", "attempts", "sent_at"]
    list_filter = ["status"]
