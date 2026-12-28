"""What the app and the dashboard can reach."""

from django.urls import path

from voishy import problems
from voishy.live import Live

handler400, handler404 = problems.bad_request, problems.not_found
handler500 = problems.server_error
urlpatterns = [path("live", Live.as_view())]
