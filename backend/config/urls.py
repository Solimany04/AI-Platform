from django.contrib import admin
from django.urls import include, path

from api.urls import key_urlpatterns, v1_urlpatterns

urlpatterns = [
    path("admin/", admin.site.urls),
    # Every JSON endpoint lives under /api/, which Next.js forwards here.
    path("api/", include("core.urls")),
    path("api/auth/", include("accounts.urls")),
    path("api/workers/", include("workers.urls")),
    path("api/", include("jobs.urls")),
    path("api/", include("destinations.urls")),
    path("api/api-keys/", include(key_urlpatterns)),
    # The public, versioned API for other apps (v2 Roadmap V2-1, D-29).
    path("api/v1/", include(v1_urlpatterns)),
]
