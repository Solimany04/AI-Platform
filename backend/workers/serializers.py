from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .models import LocalModel, PairingCode, Worker, hash_token, normalize_code


class PairingCodeSerializer(serializers.ModelSerializer):
    code = serializers.CharField(source="display_code")

    class Meta:
        model = PairingCode
        fields = ["code", "expires_at"]


class LocalModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = LocalModel
        fields = ["name", "runtime", "is_available"]


class WorkerSerializer(serializers.ModelSerializer):
    status = serializers.CharField(source="live_status")
    models = LocalModelSerializer(source="local_models", many=True, read_only=True)

    class Meta:
        model = Worker
        fields = ["id", "name", "os", "app_version", "status", "last_seen_at", "created_at", "models"]
        read_only_fields = fields


class PairSerializer(serializers.Serializer):
    """What the CLI sends to claim a code."""

    code = serializers.CharField()
    name = serializers.CharField(max_length=100)
    os = serializers.ChoiceField(choices=Worker.OS.choices)
    app_version = serializers.CharField(max_length=20)

    def validate_code(self, value):
        try:
            pairing = PairingCode.objects.get(code=normalize_code(value))
        except PairingCode.DoesNotExist:
            pairing = None
        if pairing is None or not pairing.is_usable():
            raise serializers.ValidationError("This code is wrong, used or expired. Get a new one on the website.")
        return pairing

    def create(self, validated_data):
        pairing = validated_data["code"]
        token = Worker.new_token()
        with transaction.atomic():
            # Lock the row so two CLIs racing with one code cannot both win.
            pairing = PairingCode.objects.select_for_update().get(pk=pairing.pk)
            if not pairing.is_usable():
                raise serializers.ValidationError({"code": ["This code was just used."]})
            pairing.used_at = timezone.now()
            pairing.save(update_fields=["used_at"])
            worker = Worker.objects.create(
                user=pairing.user,
                pairing_code=pairing,
                name=validated_data["name"],
                os=validated_data["os"],
                app_version=validated_data["app_version"],
                token_hash=hash_token(token),
            )
        worker.plain_token = token  # handed back once, never stored
        return worker
