"""What the app and the dashboard can reach."""

from voishy import problems

handler400, handler404 = problems.bad_request, problems.not_found
handler500 = problems.server_error
urlpatterns = []
