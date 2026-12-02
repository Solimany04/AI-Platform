from rest_framework import serializers

from .models import MAX_ACTIVE_KEYS, ApiKey


class ApiKeySerializer(serializers.ModelSerializer):
    class Meta:
        model = ApiKey
        fields = ["id", "name", "prefix", "created_at", "last_used_at", "revoked_at"]
        read_only_fields = ["id", "prefix", "created_at", "last_used_at", "revoked_at"]

    def validate_name(self, name):
        name = name.strip()
        if not name:
            raise serializers.ValidationError("Give the key a name, for example the app that will use it.")
        return name

    def validate(self, data):
        user = self.context["request"].user
        if ApiKey.objects.filter(user=user, revoked_at__isnull=True).count() >= MAX_ACTIVE_KEYS:
            raise serializers.ValidationError(f"You can have {MAX_ACTIVE_KEYS} active keys. Revoke one first.")
        return data

    def create(self, validated_data):
        api_key, raw_key = ApiKey.issue(self.context["request"].user, validated_data["name"])
        api_key.raw_key = raw_key  # shown once by the view, never saved
        return api_key
