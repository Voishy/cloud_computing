"""What the app and the dashboard can reach."""

from django.contrib import admin
from django.urls import path
from django.views.generic import RedirectView
from drf_spectacular.views import (
    SpectacularJSONAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from voishy import problems
from voishy.articles.views import Articles, OneArticle
from voishy.devices.views import Device, Devices
from voishy.live import Live
from voishy.movies.views import Movies, OneMovie
from voishy.practice.views import Health, Report, Scores

handler400, handler404 = problems.bad_request, problems.not_found
handler500 = problems.server_error
urlpatterns = [
    path("admin", RedirectView.as_view(url="/admin/")),
    path("admin/", admin.site.urls),
    path("live", Live.as_view()),
    path("health", Health.as_view()),
    path("v1/devices", Devices.as_view()),
    path("v1/device", Device.as_view()),
    path("v1/scores", Scores.as_view()),
    path("v1/report", Report.as_view()),
    path("v1/articles", Articles.as_view()),
    path("v1/articles/<int:number>", OneArticle.as_view()),
    path("v1/movies", Movies.as_view()),
    path("v1/movies/<int:number>", OneMovie.as_view()),
    path("openapi.json", SpectacularJSONAPIView.as_view(), name="openapi"),
    path("docs", SpectacularSwaggerView.as_view(url_name="openapi")),
    path("redoc", SpectacularRedocView.as_view(url_name="openapi")),
]
