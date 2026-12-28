"""What the app and the dashboard can reach."""

from django.urls import path
from drf_spectacular.views import (
    SpectacularJSONAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from voishy import problems
from voishy.devices.views import Device, Devices
from voishy.live import Live
from voishy.practice.views import Health, Scores

handler400, handler404 = problems.bad_request, problems.not_found
handler500 = problems.server_error
urlpatterns = [
    path("live", Live.as_view()),
    path("health", Health.as_view()),
    path("v1/devices", Devices.as_view()),
    path("v1/device", Device.as_view()),
    path("v1/scores", Scores.as_view()),
    path("openapi.json", SpectacularJSONAPIView.as_view(), name="openapi"),
    path("docs", SpectacularSwaggerView.as_view(url_name="openapi")),
    path("redoc", SpectacularRedocView.as_view(url_name="openapi")),
]
