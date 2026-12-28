"""Both services in one process, so that a test goes the whole way without a network."""

from voishy import scorer_urls, web_urls
from voishy.web_urls import handler400, handler404, handler500  # noqa: F401

urlpatterns = web_urls.urlpatterns + scorer_urls.urlpatterns
