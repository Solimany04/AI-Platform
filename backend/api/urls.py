from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

from . import v1, views

# Website-only: managing keys (mounted at /api/api-keys/).
key_urlpatterns = [
    path("", views.ApiKeyListView.as_view(), name="api-key-list"),
    path("<uuid:pk>/revoke/", views.RevokeApiKeyView.as_view(), name="api-key-revoke"),
]

# The public, versioned API (mounted at /api/v1/).
v1_urlpatterns = [
    path("task-types/", v1.V1TaskTypeListView.as_view(), name="v1-task-type-list"),
    path("jobs/", v1.V1JobListView.as_view(), name="v1-job-list"),
    path("jobs/<uuid:pk>/", v1.V1JobDetailView.as_view(), name="v1-job-detail"),
    path("jobs/<uuid:pk>/cancel/", v1.V1JobCancelView.as_view(), name="v1-job-cancel"),
    path("jobs/<uuid:pk>/result/", v1.V1JobResultView.as_view(), name="v1-job-result"),
    # The docs are public, so a developer can read them before signing up.
    path(
        "schema/",
        SpectacularAPIView.as_view(authentication_classes=[], permission_classes=[AllowAny]),
        name="v1-schema",
    ),
    path(
        "docs/",
        SpectacularSwaggerView.as_view(url_name="v1-schema", authentication_classes=[], permission_classes=[AllowAny]),
        name="v1-docs",
    ),
]
