from django.urls import path

from . import views

urlpatterns = [
    path("task-types/", views.TaskTypeListView.as_view(), name="task-type-list"),
    path("scripts/", views.ScriptListView.as_view(), name="script-list"),
    path("scripts/<uuid:pk>/", views.ScriptDetailView.as_view(), name="script-detail"),
    path("scripts/<uuid:pk>/activate/", views.ActivateScriptView.as_view(), name="script-activate"),
    path("jobs/", views.JobListView.as_view(), name="job-list"),
    path("jobs/<uuid:pk>/", views.JobDetailView.as_view(), name="job-detail"),
    path("jobs/<uuid:pk>/cancel/", views.CancelJobView.as_view(), name="job-cancel"),
]
