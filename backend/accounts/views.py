"""
Account endpoints for the website. They use Django's own session login:
after login() Django sets a `sessionid` cookie, and every later request
from the browser carries it (D-17).

CSRF: the browser first calls GET /api/auth/csrf/ to receive a
`csrftoken` cookie, then sends that value back in the X-CSRFToken header
on every POST. Django rejects a POST without it.
"""

from django.contrib.auth import login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import LoginSerializer, SignupSerializer, UserSerializer


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Sets the csrftoken cookie. Call once before the first POST."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


# REST framework only checks CSRF for users who are already logged in.
# csrf_protect makes signup and login check it too, which blocks a
# hostile site from logging a victim into an attacker's account.
@method_decorator(csrf_protect, name="dispatch")
class SignupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        login(request, user)  # new users are logged in straight away
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        login(request, user)  # also rotates the session id
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    # Only IsAuthenticated, not the read-only demo rule: the demo account
    # must still be able to log out.
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)  # deletes the session on the server
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """Who is logged in. The website calls this to decide what to show."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)
