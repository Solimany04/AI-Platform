from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .consumers import group_name
from .models import PairingCode, Worker
from .serializers import PairingCodeSerializer, PairSerializer, WorkerSerializer


class WorkerListView(APIView):
    """GET: the logged-in user's workers, newest first."""

    def get(self, request):
        # prefetch_related loads every worker's models in one extra query
        # instead of one query per worker.
        workers = Worker.objects.filter(user=request.user).prefetch_related("local_models")
        return Response(WorkerSerializer(workers, many=True).data)


class PairingCodeView(APIView):
    """POST: a new one-time code for the logged-in user."""

    def post(self, request):
        pairing = PairingCode.issue(request.user)
        # The website shows this in the pair command, when the server is
        # not on localhost (workers connect to Django directly).
        data = {**PairingCodeSerializer(pairing).data, "server": settings.PUBLIC_API_URL or None}
        return Response(data, status=status.HTTP_201_CREATED)


class PairView(APIView):
    """
    POST from the worker CLI. No login: the one-time code is the proof.
    Throttled so nobody can guess codes quickly.
    """

    permission_classes = [AllowAny]
    authentication_classes = []  # the CLI has no session cookie
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "worker_pair"

    def post(self, request):
        serializer = PairSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        worker = serializer.save()
        return Response(
            {"worker_id": str(worker.id), "token": worker.plain_token},
            status=status.HTTP_201_CREATED,
        )


class RevokeWorkerView(APIView):
    """POST: stop trusting a worker's token, for example on a lost laptop."""

    def post(self, request, pk):
        worker = get_object_or_404(Worker, pk=pk, user=request.user)
        worker.status = Worker.Status.REVOKED
        worker.save(update_fields=["status"])
        # If the worker is connected right now, tell its socket to close.
        async_to_sync(get_channel_layer().group_send)(group_name(worker.id), {"type": "worker.revoked"})
        return Response(WorkerSerializer(worker).data)
