"""How often one address may ask. Scoring has its own limits, in `practice/limits.py`."""

from collections.abc import Callable
from math import ceil

from django.core.cache import caches
from django.http import HttpRequest, HttpResponse
from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle

from voishy.practice.visitor import home
from voishy.problems import Problem, plain


class PerAddress(SimpleRateThrottle):
    cache = caches["addresses"]  # in memory, so no address is stored
    scope, rate = "other", "60/min"

    def get_cache_key(self, request: Request | HttpRequest, view) -> str:
        return f"{self.scope}-{home(request)}"

    def check(self, request: Request | HttpRequest) -> None:
        if not self.allow_request(request, None):  # type: ignore[arg-type]
            detail = "The limit for this address is reached."
            raise Problem("too_many_requests", detail, retry_after=ceil(self.wait() or 1))


class NewAccounts(PerAddress):
    scope, rate = "new-accounts", "10/day"


class SignIns(PerAddress):
    """The lock counts for each email. This one is for somebody who tries many."""

    scope, rate = "sign-ins", "10/min"


class Throttle:
    """Stands before the key is checked, so that wrong keys count as well."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        try:
            if request.path == "/admin/login/" and request.method == "POST":
                SignIns().check(request)
            elif request.path.startswith("/v1/") and request.path != "/v1/scores":
                PerAddress().check(request)
        except Problem as problem:
            return plain(problem)
        return self.get_response(request)
