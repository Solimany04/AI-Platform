from django.urls import path

from . import views

urlpatterns = [
    path("destinations/", views.DestinationListView.as_view(), name="destination-list"),
    path("destinations/telegram/", views.AddTelegramView.as_view(), name="destination-add-telegram"),
    path("destinations/<uuid:pk>/", views.DestinationDetailView.as_view(), name="destination-detail"),
    path("destinations/<uuid:pk>/chats/", views.RecentChatsView.as_view(), name="destination-chats"),
    path("destinations/<uuid:pk>/chat/", views.ChooseChatView.as_view(), name="destination-choose-chat"),
    path("deliveries/<uuid:pk>/retry/", views.RetryDeliveryView.as_view(), name="delivery-retry"),
    path("telegram/webhook/<uuid:pk>/", views.TelegramWebhookView.as_view(), name="telegram-webhook"),
]
