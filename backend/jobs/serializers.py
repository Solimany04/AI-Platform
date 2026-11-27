import hashlib

from django.core.files.base import ContentFile
from django.db import transaction
from rest_framework import serializers

from .inputs import MAX_INPUT_BYTES, MAX_QUESTIONS, MAX_SCRIPT_BYTES, check_script, split_questions
from destinations.models import Delivery, Destination
from destinations.serializers import DeliverySerializer

from .models import Attachment, Job, JobEvent, Script, TaskType


class TaskTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskType
        fields = ["slug", "name", "description", "requires_script"]


def active_task_type_field():
    # Clients name task types by slug ("quiz"), not by id.
    return serializers.SlugRelatedField(slug_field="slug", queryset=TaskType.objects.filter(is_active=True))


def read_text_file(upload, max_bytes: int, label: str) -> str:
    if upload.size > max_bytes:
        raise serializers.ValidationError(f"{label} is too big (limit {max_bytes // 1000} KB).")
    try:
        return upload.read().decode("utf-8-sig")  # -sig drops the BOM Windows editors add
    except UnicodeDecodeError:
        raise serializers.ValidationError(f"{label} must be UTF-8 text.")


# Scripts ------------------------------------------------------------------


class ScriptSerializer(serializers.ModelSerializer):
    task_type = serializers.SlugRelatedField(slug_field="slug", read_only=True)

    class Meta:
        model = Script
        fields = ["id", "task_type", "version", "sha256", "notes", "is_active", "created_at"]
        read_only_fields = fields


class ScriptDetailSerializer(ScriptSerializer):
    class Meta(ScriptSerializer.Meta):
        fields = ScriptSerializer.Meta.fields + ["code"]
        read_only_fields = fields


class ScriptUploadSerializer(serializers.Serializer):
    task_type = active_task_type_field()
    file = serializers.FileField()
    notes = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_task_type(self, task_type):
        if not task_type.requires_script:
            raise serializers.ValidationError(f"{task_type.name} does not use scripts.")
        return task_type

    def validate_file(self, upload):
        if not upload.name.lower().endswith(".py"):
            raise serializers.ValidationError("Upload a .py file.")
        code = read_text_file(upload, MAX_SCRIPT_BYTES, "The script")
        problems = check_script(code)
        if problems:
            raise serializers.ValidationError(problems)
        return code  # from here on, "file" holds the code as text

    def create(self, validated_data):
        return Script.upload(
            user=self.context["request"].user,
            task_type=validated_data["task_type"],
            code=validated_data["file"],
            notes=validated_data.get("notes", ""),
        )


# Jobs ---------------------------------------------------------------------


class JobEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobEvent
        fields = ["level", "message", "progress_pct", "created_at"]


class AttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attachment
        fields = ["kind", "original_name", "size_bytes"]


class JobSerializer(serializers.ModelSerializer):
    task_type = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    script_version = serializers.IntegerField(source="script.version", read_only=True, default=None)
    worker_name = serializers.CharField(source="worker.name", read_only=True, default=None)
    question_count = serializers.IntegerField(source="params.question_count", read_only=True, default=None)

    class Meta:
        model = Job
        fields = [
            "id", "task_type", "status", "source", "script_version", "worker_name", "question_count",
            "error_message", "queued_at", "started_at", "finished_at",
        ]
        read_only_fields = fields


class JobDetailSerializer(JobSerializer):
    events = JobEventSerializer(many=True, read_only=True)
    attachments = AttachmentSerializer(many=True, read_only=True)
    polls = serializers.SerializerMethodField()
    deliveries = DeliverySerializer(many=True, read_only=True)

    class Meta(JobSerializer.Meta):
        fields = JobSerializer.Meta.fields + ["events", "attachments", "polls", "deliveries"]
        read_only_fields = fields


    def get_polls(self, job):
        result = getattr(job, "result", None)  # one-to-one: missing until the job succeeds
        return result.output if result else None


class JobCreateSerializer(serializers.Serializer):
    """A quiz job: the questions come as pasted text or as a .txt file."""

    task_type = active_task_type_field()
    text = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)
    file = serializers.FileField(required=False)
    # Where to send the result besides the website: the user's own active ones.
    destinations = serializers.PrimaryKeyRelatedField(many=True, required=False, queryset=Destination.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.context["request"].user
        self.fields["destinations"].child_relation.queryset = Destination.objects.filter(user=user, is_active=True)

    def validate(self, data):
        user = self.context["request"].user
        task_type = data["task_type"]
        text, upload = data.get("text", ""), data.get("file")

        if bool(text.strip()) == bool(upload):
            raise serializers.ValidationError("Paste the questions or upload a .txt file, not both.")
        if upload:
            if not upload.name.lower().endswith(".txt"):
                raise serializers.ValidationError({"file": ["Upload a .txt file."]})
            text = read_text_file(upload, MAX_INPUT_BYTES, "The file")
            data["original_name"] = upload.name
        else:
            if len(text.encode()) > MAX_INPUT_BYTES:
                raise serializers.ValidationError({"text": ["The text is too long (limit 1000 KB)."]})
            data["original_name"] = "pasted.txt"

        questions = split_questions(text)
        if not questions:
            raise serializers.ValidationError("No questions found. Leave a blank line between questions.")
        if len(questions) > MAX_QUESTIONS:
            raise serializers.ValidationError(f"Too many questions ({len(questions)}); the limit is {MAX_QUESTIONS}.")

        data["script"] = None
        if task_type.requires_script:
            data["script"] = Script.objects.filter(user=user, task_type=task_type, is_active=True).first()
            if data["script"] is None:
                raise serializers.ValidationError(f"Upload a {task_type.name} script first.")

        data["text"] = text
        data["question_count"] = len(questions)
        return data

    def create(self, data):
        content = data["text"].encode()
        with transaction.atomic():
            job = Job.objects.create(
                user=self.context["request"].user,
                task_type=data["task_type"],
                script=data["script"],
                source=Job.Source.WEB,
                params={"question_count": data["question_count"]},
            )
            Attachment.objects.create(
                job=job,
                kind=Attachment.Kind.QUIZ_SOURCE,
                file=ContentFile(content, name="input.txt"),
                original_name=data["original_name"][:255],
                size_bytes=len(content),
                sha256=hashlib.sha256(content).hexdigest(),
            )
            count = data["question_count"]
            for destination in data.get("destinations", []):
                Delivery.objects.create(job=job, destination=destination)
            job.log(f"Queued with {count} question{'' if count == 1 else 's'}. Waiting for your PC worker.")
        return job
