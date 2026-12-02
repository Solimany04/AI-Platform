"""
The public, versioned REST API: /api/v1/ (v2 Roadmap V2-1, takes over M5).

Other apps submit jobs here with an API key (D-29); a logged-in browser can
use it too, for example from the Swagger page at /api/v1/docs/.

These views reuse the website's serializers and submit logic, so a job made
through the API is exactly the same as one made on the website, only with
source "api". Detail and cancel are the website's own views with API key
authentication added.

Why /v1/: once other people's code calls an endpoint, changing its shape
breaks them. A version in the path lets a later /v2/ change things while
/v1/ keeps working.
"""

from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from jobs import dispatch, views as job_views
from jobs.models import Job, TaskType
from jobs.serializers import JobCreateSerializer, JobDetailSerializer, JobSerializer, TaskTypeSerializer

from . import idempotency
from .authentication import ApiKeyAuthentication
from .pagination import JobCursorPagination
from .throttling import ApiKeyJobCreateThrottle, ApiKeyRateThrottle

V1_AUTHENTICATION = [ApiKeyAuthentication, SessionAuthentication]
V1_THROTTLES = [ApiKeyRateThrottle]


class V1TaskTypeListView(APIView):
    authentication_classes = V1_AUTHENTICATION
    throttle_classes = V1_THROTTLES

    @extend_schema(
        summary="List task types",
        description="The task types you can submit jobs for, such as `quiz`.",
        responses=TaskTypeSerializer(many=True),
        tags=["Task types"],
    )
    def get(self, request):
        return Response(TaskTypeSerializer(TaskType.objects.filter(is_active=True), many=True).data)


class V1JobListView(ListAPIView):
    authentication_classes = V1_AUTHENTICATION
    throttle_classes = V1_THROTTLES
    serializer_class = JobSerializer
    pagination_class = JobCursorPagination

    def get_throttles(self):
        if self.request.method == "POST":
            return [throttle() for throttle in [*V1_THROTTLES, ApiKeyJobCreateThrottle]]
        return super().get_throttles()

    def get_queryset(self):
        jobs = Job.objects.filter(user=self.request.user).select_related("task_type", "script", "worker")
        status_filter = self.request.query_params.get("status")
        if status_filter:
            if status_filter not in Job.Status.values:
                raise ValidationError({"status": [f"Use one of: {', '.join(Job.Status.values)}."]})
            jobs = jobs.filter(status=status_filter)
        task_type = self.request.query_params.get("task_type")
        if task_type:
            jobs = jobs.filter(task_type__slug=task_type)
        return jobs

    @extend_schema(
        summary="List your jobs",
        description="Newest first, 20 per page (up to 100 with `page_size`). Follow `next` for the next page.",
        parameters=[
            OpenApiParameter("status", str, enum=Job.Status.values, description="Only jobs in this state."),
            OpenApiParameter("task_type", str, description="Only jobs of this task type, by slug (`quiz`)."),
        ],
        tags=["Jobs"],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Submit a job",
        description=(
            "Send the questions as `text`, or upload a `.txt` file as multipart form data. "
            "The job waits until your PC worker picks it up.\n\n"
            "Send an `Idempotency-Key` header (any unique string, such as a UUID) to make retries safe: "
            "a retry with the same key and body returns the first job instead of creating a second one. "
            "Keys are remembered for 24 hours."
        ),
        request=JobCreateSerializer,
        parameters=[
            OpenApiParameter(
                idempotency.HEADER, str, OpenApiParameter.HEADER,
                description="Optional. The same value on every retry of one request.",
            )
        ],
        responses={
            201: JobDetailSerializer,
            200: OpenApiResponse(JobDetailSerializer, description="A retry: the job the first request created."),
            400: OpenApiResponse(description="The request is not valid."),
            422: OpenApiResponse(description="The Idempotency-Key was used for a different request."),
            429: OpenApiResponse(description="Too many requests or new jobs for this key; see Retry-After."),
        },
        tags=["Jobs"],
    )
    def post(self, request, *args, **kwargs):
        try:
            key = idempotency.read_key(request)
            fingerprint = idempotency.request_fingerprint(request) if key else None
            if key:
                job = idempotency.find_replay(request.user, key, fingerprint)
                if job is not None:
                    return self._job_response(job, status.HTTP_200_OK, replayed=True)
        except idempotency.IdempotencyError as err:
            return Response({"detail": str(err)}, status=err.status_code)

        serializer = JobCreateSerializer(data=request.data, context={"request": request, "source": Job.Source.API})
        serializer.is_valid(raise_exception=True)

        if key:
            try:
                job, created = idempotency.create_once(request.user, key, fingerprint, serializer.save)
            except idempotency.IdempotencyError as err:
                return Response({"detail": str(err)}, status=err.status_code)
            if not created:
                return self._job_response(job, status.HTTP_200_OK, replayed=True)
        else:
            job = serializer.save()

        dispatch.notify_jobs_available(request.user.id)
        return self._job_response(job, status.HTTP_201_CREATED)

    def _job_response(self, job, code, replayed=False):
        job = (
            Job.objects.select_related("task_type", "script", "worker")
            .prefetch_related("events", "attachments", "deliveries__destination")
            .get(pk=job.pk)
        )
        response = Response(JobDetailSerializer(job).data, status=code)
        if replayed:
            response["Idempotent-Replayed"] = "true"
        return response


class V1JobDetailView(job_views.JobDetailView):
    authentication_classes = V1_AUTHENTICATION
    throttle_classes = V1_THROTTLES

    @extend_schema(
        summary="Get a job",
        description="Status, progress events, deliveries and, once it succeeded, the polls.",
        responses=JobDetailSerializer,
        tags=["Jobs"],
    )
    def get(self, request, pk):
        return super().get(request, pk)


class V1JobCancelView(job_views.CancelJobView):
    authentication_classes = V1_AUTHENTICATION
    throttle_classes = V1_THROTTLES

    @extend_schema(
        summary="Cancel a job",
        description="Only a queued or running job can be cancelled. A running job is stopped on your PC.",
        request=None,
        responses={200: JobDetailSerializer, 409: OpenApiResponse(description="The job already finished.")},
        tags=["Jobs"],
    )
    def post(self, request, pk):
        return super().post(request, pk)


class V1JobResultView(APIView):
    authentication_classes = V1_AUTHENTICATION
    throttle_classes = V1_THROTTLES

    @extend_schema(
        summary="Get a job's result",
        description="Only the output, without the job's history. 409 while the job has no result yet.",
        responses={
            200: inline_serializer(
                "JobResult",
                {
                    "job_id": serializers.UUIDField(),
                    "task_type": serializers.CharField(),
                    "output": serializers.JSONField(help_text="For a quiz: the list of polls."),
                    "created_at": serializers.DateTimeField(),
                },
            ),
            409: OpenApiResponse(OpenApiTypes.OBJECT, description="No result yet; `status` says why."),
        },
        tags=["Jobs"],
    )
    def get(self, request, pk):
        job = get_object_or_404(Job.objects.select_related("task_type", "result"), pk=pk, user=request.user)
        result = getattr(job, "result", None)
        if result is None:
            return Response(
                {"detail": f"This job has no result yet. It is {job.status}.", "status": job.status},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            {"job_id": job.id, "task_type": job.task_type.slug, "output": result.output, "created_at": result.created_at}
        )
