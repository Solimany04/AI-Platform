from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # Every JSON endpoint lives under /api/, which Next.js forwards here.
    path("api/", include("core.urls")),
    path("api/auth/", include("accounts.urls")),
    path("api/workers/", include("workers.urls")),
    path("api/", include("jobs.urls")),
    path("api/", include("destinations.urls")),
]
