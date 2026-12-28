"""What `web` can reach. Compose gives this service no port to the outside."""

from django.urls import path

from voishy import problems
from voishy.scorer.views import Rate, Status, Words

handler400, handler404 = problems.bad_request, problems.not_found
handler500 = problems.server_error
urlpatterns = [
    path("internal/rate", Rate.as_view()),
    path("internal/words", Words.as_view()),
    path("internal/status", Status.as_view()),
]
