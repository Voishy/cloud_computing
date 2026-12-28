"""What the app and the dashboard can reach."""

from django.urls import path

from voishy import problems
from voishy.live import Live
from voishy.practice.views import Health, Scores

handler400, handler404 = problems.bad_request, problems.not_found
handler500 = problems.server_error
urlpatterns = [
    path("live", Live.as_view()),
    path("health", Health.as_view()),
    path("v1/scores", Scores.as_view()),
]
