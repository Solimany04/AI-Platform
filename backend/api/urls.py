from django.urls import path

from . import views

# Website-only: managing keys (mounted at /api/api-keys/).
key_urlpatterns = [
    path("", views.ApiKeyListView.as_view(), name="api-key-list"),
    path("<uuid:pk>/revoke/", views.RevokeApiKeyView.as_view(), name="api-key-revoke"),
]

# The public, versioned API (mounted at /api/v1/).
v1_urlpatterns = [
    path("task-types/", views.V1TaskTypeListView.as_view(), name="v1-task-type-list"),
]
