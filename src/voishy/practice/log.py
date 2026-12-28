"""One line for each request for scores: never the text, never an address."""

import json
import logging
import time
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

log = logging.getLogger("voishy")


class LogScores:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        started = time.monotonic()
        answer = self.get_response(request)
        if request.path == "/v1/scores":
            code = "ok" if answer.status_code == 200 else json.loads(answer.content)["code"]
            took = time.monotonic() - started
            log.info("scores %d %s %.1f s", answer.status_code, code, took)
        return answer
