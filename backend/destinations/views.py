from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from jobs.models import Job

from . import telegram
from .models import Delivery, Destination
from .sender import run_in_background
from .serializers import AddTelegramSerializer, ChooseChatSerializer, DeliverySerializer, DestinationSerializer

CONNECTED_TEXT = "This chat is now connected to AI Platform. Your quiz polls will arrive here."


def telegram_error(err: telegram.TelegramError):
    return Response({"detail": f"Telegram said: {err.description}"}, status=status.HTTP_400_BAD_REQUEST)


class DestinationListView(APIView):
    def get(self, request):
        return Response(DestinationSerializer(Destination.objects.filter(user=request.user), many=True).data)


class AddTelegramView(APIView):
    """Step 1: the user pastes their bot token. We check it with getMe."""

    def post(self, request):
        serializer = AddTelegramSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["token"]
        try:
            bot = telegram.get_me(token)
        except telegram.TelegramError as err:
            return telegram_error(err)
        destination = Destination(
            user=request.user,
            kind=Destination.Kind.TELEGRAM,
            label=serializer.validated_data.get("label") or bot.get("first_name") or bot["username"],
            config={"bot_username": bot.get("username", ""), "bot_name": bot.get("first_name", "")},
        )
        destination.set_secret(token)
        destination.save()
        return Response(DestinationSerializer(destination).data, status=status.HTTP_201_CREATED)


class RecentChatsView(APIView):
    """Step 2: after the user writes to the bot, list the chats it saw."""

    def get(self, request, pk):
        destination = get_object_or_404(Destination, pk=pk, user=request.user, kind=Destination.Kind.TELEGRAM)
        try:
            chats = telegram.recent_chats(destination.get_secret())
        except telegram.TelegramError as err:
            if err.code == 409:  # the bot has a webhook or another program reads its updates
                return Response(
                    {"detail": "Another program is reading this bot's messages (a webhook or your old bot). "
                     "Stop it, then try again."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return telegram_error(err)
        return Response(chats)


class ChooseChatView(APIView):
    """Step 3: the user picks a chat. A test message proves the bot can post there."""

    def post(self, request, pk):
        destination = get_object_or_404(Destination, pk=pk, user=request.user, kind=Destination.Kind.TELEGRAM)
        serializer = ChooseChatSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        chat_id = serializer.validated_data["chat_id"]
        token = destination.get_secret()
        try:
            known = {chat["id"]: chat for chat in telegram.recent_chats(token)}
            if chat_id not in known:
                return Response(
                    {"detail": "The bot has not seen this chat. Send it a message there, then look again."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            telegram.send_message(token, chat_id, CONNECTED_TEXT)
        except telegram.TelegramError as err:
            return telegram_error(err)
        chat = known[chat_id]
        destination.config.update({"chat_id": chat_id, "chat_type": chat["type"], "chat_title": chat["title"]})
        destination.is_active = True
        destination.save(update_fields=["config", "is_active"])
        return Response(DestinationSerializer(destination).data)


class DestinationDetailView(APIView):
    def delete(self, request, pk):
        get_object_or_404(Destination, pk=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RetryDeliveryView(APIView):
    """Send again what a failed delivery did not send."""

    def post(self, request, pk):
        delivery = get_object_or_404(Delivery, pk=pk, job__user=request.user)
        if delivery.status != Delivery.Status.FAILED or delivery.job.status != Job.Status.SUCCEEDED:
            return Response({"detail": "Only failed deliveries of finished jobs can be retried."},
                            status=status.HTTP_409_CONFLICT)
        delivery.status = Delivery.Status.PENDING
        delivery.attempts += 1
        delivery.save(update_fields=["status", "attempts"])
        run_in_background(delivery.id)
        delivery.refresh_from_db()
        return Response(DeliverySerializer(delivery).data)
