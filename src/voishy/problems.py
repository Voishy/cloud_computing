"""Every error the app can get, in one shape, and what the log may say about it."""

import logging
import sys
from collections.abc import Callable
from typing import Any, Literal

from django.conf import settings
from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.http.request import UnreadablePostError
from rest_framework.exceptions import APIException
from rest_framework.response import Response

log = logging.getLogger("voishy")
MEDIA_TYPE = "application/problem+json"
Code = Literal[
    "upload_too_large",
    "not_wav",
    "recording_too_long",
    "text_too_long",
    "text_empty",
    "unknown_words",
    "recording_unclear",
    "invalid_request",
    "device_unknown",
    "device_blocked",
    "not_found",
    "too_many_requests",
    "server_busy",
    "internal_error",
]
USUAL: dict[Code, tuple[int, str]] = {
    "upload_too_large": (413, "The upload is too large"),
    "not_wav": (415, "The recording is not a usable WAV file"),
    "recording_too_long": (422, "The recording is too long"),
    "text_too_long": (422, "The text is too long"),
    "text_empty": (422, "The text has no words"),
    "unknown_words": (422, "Some words are not known"),
    "recording_unclear": (422, "The recording is unclear"),
    "invalid_request": (422, "The request is not valid"),
    "device_unknown": (401, "This phone is not known"),
    "device_blocked": (403, "This phone is blocked"),
    "not_found": (404, "Not found"),
    "too_many_requests": (429, "Too many requests"),
    "server_busy": (503, "The server is busy"),
    "internal_error": (500, "Something went wrong"),
}


class Problem(Exception):
    def __init__(
        self,
        code: Code,
        detail: str,
        *,
        status: int | None = None,
        words: list[str] | None = None,
        retry_after: int | None = None,
    ):
        super().__init__(code)
        usual, title = USUAL[code]
        self.body: dict[str, Any] = {
            "title": title,
            "status": status or usual,
            "detail": detail,
            "code": code,
        }
        if words is not None:
            self.body["words"] = words
        self.headers = {} if retry_after is None else {"Retry-After": str(retry_after)}
        if code == "device_unknown":  # some HTTP clients choke on a 401 without it
            self.headers["WWW-Authenticate"] = "Bearer"


def _as_problem(error: BaseException | None) -> Problem:
    if isinstance(error, Problem):
        return error
    if isinstance(error, Http404):
        return Problem("invalid_request", "Not found.", status=404)
    if isinstance(error, PermissionDenied):
        return Problem("invalid_request", "Not allowed.", status=403)
    if isinstance(error, (SuspiciousOperation, UnreadablePostError)):
        return Problem("invalid_request", "The form could not be read.")
    if isinstance(error, APIException):
        # A broken form is a 400 in the framework, and a 422 here.
        status = 422 if error.status_code == 400 else error.status_code
        return Problem("invalid_request", str(error.detail), status=status)
    # Only the type: the message may hold the user's text.
    log.error("unexpected: %s", type(error).__name__)
    return Problem("internal_error", "Try again later.")


def answer(error: Exception, context: dict) -> Response:
    """For errors inside a view of Django REST Framework."""
    problem = _as_problem(error)
    status = problem.body["status"]
    return Response(problem.body, status, headers=problem.headers, content_type=MEDIA_TYPE)


def plain(problem: Problem) -> JsonResponse:
    body = problem.body
    return JsonResponse(
        body, status=body["status"], headers=problem.headers, content_type=MEDIA_TYPE
    )


# For errors anywhere else. The URL files name these three.
def not_found(request: HttpRequest, exception: Exception) -> JsonResponse:
    return plain(_as_problem(Http404()))


def bad_request(request: HttpRequest, exception: Exception) -> JsonResponse:
    return plain(Problem("invalid_request", "The request could not be read.", status=400))


def server_error(request: HttpRequest) -> JsonResponse:
    return plain(_as_problem(sys.exc_info()[1]))


class Guard:
    """Refuse a too large upload before anything reads it."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        size = request.META.get("CONTENT_LENGTH") or ""
        if "HTTP_TRANSFER_ENCODING" in request.META:  # sent in pieces, and Django reads none
            return plain(Problem("invalid_request", "Send the Content-Length.", status=411))
        # The scorer service gets the same recording again, in a slightly larger form.
        internal = request.path.startswith("/internal/")
        if size.isdecimal() and int(size) > settings.VOISHY["max_upload_bytes"] and not internal:
            return plain(Problem("upload_too_large", "Send a shorter recording."))
        return self.get_response(request)
