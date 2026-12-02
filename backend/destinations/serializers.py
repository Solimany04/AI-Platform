import re

from rest_framework import serializers

from .models import Delivery, Destination

BOT_TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{30,}$")


class DestinationSerializer(serializers.ModelSerializer):
    """What the website sees. The bot token never leaves the server."""

    bot_username = serializers.CharField(source="config.bot_username", default="", read_only=True)
    chat_title = serializers.CharField(source="config.chat_title", default="", read_only=True)
    chat_type = serializers.CharField(source="config.chat_type", default="", read_only=True)

    class Meta:
        model = Destination
        fields = ["id", "kind", "label", "bot_username", "chat_title", "chat_type", "is_active", "created_at"]
        read_only_fields = fields


class AddTelegramSerializer(serializers.Serializer):
    token = serializers.CharField(trim_whitespace=True)
    label = serializers.CharField(max_length=100, required=False, allow_blank=True)

    def validate_token(self, value):
        if not BOT_TOKEN_RE.match(value):
            raise serializers.ValidationError("This does not look like a bot token. Copy it from @BotFather.")
        return value


class ChooseChatSerializer(serializers.Serializer):
    chat_id = serializers.IntegerField()


class DeliverySerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="destination.label", read_only=True)
    chat_title = serializers.SerializerMethodField()

    class Meta:
        model = Delivery
        fields = ["id", "label", "chat_title", "status", "attempts", "sent_count", "last_error", "sent_at"]
        read_only_fields = fields

    def get_chat_title(self, delivery) -> str:
        if delivery.job.reply_chat_id:  # a Telegram job answers the chat that sent it
            return delivery.job.params.get("reply_chat_title", "")
        return delivery.destination.config.get("chat_title", "")
