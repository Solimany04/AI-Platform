from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from . import dispatch
from .models import Job, Script, TaskType
from .serializers import (
    JobCreateSerializer,
    JobDetailSerializer,
    JobSerializer,
    ScriptDetailSerializer,
    ScriptSerializer,
    ScriptUploadSerializer,
    TaskTypeSerializer,
)

# Uploads arrive as multipart form data (a file plus fields).
UPLOAD_PARSERS = [MultiPartParser, FormParser, JSONParser]


class TaskTypeListView(APIView):
    def get(self, request):
        return Response(TaskTypeSerializer(TaskType.objects.filter(is_active=True), many=True).data)


class ScriptListView(APIView):
    """GET: your scripts, newest version first. POST: upload a new version."""

    parser_classes = UPLOAD_PARSERS

    def get(self, request):
        scripts = Script.objects.filter(user=request.user).select_related("task_type")
        return Response(ScriptSerializer(scripts, many=True).data)

    def post(self, request):
        serializer = ScriptUploadSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        script = serializer.save()
        return Response(ScriptDetailSerializer(script).data, status=status.HTTP_201_CREATED)


class ScriptDetailView(APIView):
    def get(self, request, pk):
        script = get_object_or_404(Script, pk=pk, user=request.user)
        return Response(ScriptDetailSerializer(script).data)


class ActivateScriptView(APIView):
    def post(self, request, pk):
        script = get_object_or_404(Script, pk=pk, user=request.user)
        script.activate()
        return Response(ScriptSerializer(script).data)


class JobListView(APIView):
    """GET: your jobs, newest first. POST: submit a job."""

    parser_classes = UPLOAD_PARSERS

    def get(self, request):
        jobs = Job.objects.filter(user=request.user).select_related("task_type", "script", "worker")[:100]
        return Response(JobSerializer(jobs, many=True).data)

    def post(self, request):
        serializer = JobCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        job = serializer.save()
        dispatch.notify_jobs_available(request.user.id)
        return Response(JobDetailSerializer(job).data, status=status.HTTP_201_CREATED)


class JobDetailView(APIView):
    def get(self, request, pk):
        job = get_object_or_404(
            Job.objects.select_related("task_type", "script", "worker", "result").prefetch_related(
                "events", "attachments", "deliveries__destination"
            ),
            pk=pk,
            user=request.user,
        )
        return Response(JobDetailSerializer(job).data)


class CancelJobView(APIView):
    def post(self, request, pk):
        job = get_object_or_404(Job, pk=pk, user=request.user)
        if job.status not in Job.OPEN_STATUSES:
            return Response({"detail": f"This job is already {job.status}."}, status=status.HTTP_409_CONFLICT)
        job.status = Job.Status.CANCELLED
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "finished_at"])
        job.log("Cancelled by you.", level="warning")
        dispatch.notify_job_cancelled(job)  # stop the PC if it is running it
        dispatch.send_ready_polls(job)  # polls sent early stay; the deliveries are marked stopped
        return Response(JobDetailSerializer(job).data)
