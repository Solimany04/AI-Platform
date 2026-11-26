from django.urls import path

from . import views

urlpatterns = [
    path("", views.WorkerListView.as_view(), name="worker-list"),
    path("pairing-codes/", views.PairingCodeView.as_view(), name="worker-pairing-code"),
    path("pair/", views.PairView.as_view(), name="worker-pair"),
    path("<uuid:pk>/revoke/", views.RevokeWorkerView.as_view(), name="worker-revoke"),
]
