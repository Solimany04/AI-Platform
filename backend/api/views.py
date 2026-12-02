"""
Managing API keys from the website (session cookie only). The public
endpoints themselves live in api/v1.py.

Key management deliberately does not accept API keys: if a key leaks, it
must not be able to make more keys or keep itself alive.
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ApiKey
from .serializers import ApiKeySerializer


class ApiKeyListView(APIView):
    """GET: your keys, newest first. POST: make a key; the response holds it once."""

    authentication_classes = [SessionAuthentication]

    def get(self, request):
        return Response(ApiKeySerializer(ApiKey.objects.filter(user=request.user), many=True).data)

    def post(self, request):
        serializer = ApiKeySerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        api_key = serializer.save()
        return Response({**serializer.data, "key": api_key.raw_key}, status=status.HTTP_201_CREATED)


class RevokeApiKeyView(APIView):
    """POST: stop accepting a key. It stays in the list, marked revoked."""

    authentication_classes = [SessionAuthentication]

    def post(self, request, pk):
        api_key = get_object_or_404(ApiKey, pk=pk, user=request.user)
        api_key.revoke()
        return Response(ApiKeySerializer(api_key).data)
