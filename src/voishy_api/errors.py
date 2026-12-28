"""Every error the app can get, in one shape."""

import logging
from typing import Literal, get_args

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.datastructures import FormData, Headers
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("voishy")
MEDIA_TYPE = "application/problem+json"
TEXT_EMPTY = "Send the sentence that was read."
Code = Literal[
    "upload_too_large",
    "not_wav",
    "recording_too_long",
    "text_too_long",
    "text_empty",
    "unknown_words",
    "recording_unclear",
    "invalid_request",
    "too_many_requests",
    "server_busy",
    "internal_error",
]
_STATUS: dict[Code, tuple[int, str]] = {
    "upload_too_large": (413, "The upload is too large"),
    "not_wav": (415, "The recording is not a usable WAV file"),
    "recording_too_long": (422, "The recording is too long"),
    "text_too_long": (422, "The text is too long"),
    "text_empty": (422, "The text has no words"),
    "unknown_words": (422, "Some words are not known"),
    "recording_unclear": (422, "The recording is unclear"),
    "invalid_request": (422, "The request is not valid"),
    "too_many_requests": (429, "Too many requests"),
    "server_busy": (503, "The server is busy"),
    "internal_error": (500, "Something went wrong"),
}


class ProblemBody(BaseModel):
    title: str
    status: int
    detail: str
    code: Code
    words: list[str] | None = Field(None, description="Only with `unknown_words`.")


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
        usual, title = _STATUS[code]
        self.body = ProblemBody(
            title=title, status=status or usual, detail=detail, code=code, words=words
        )
        self.headers = {} if retry_after is None else {"Retry-After": str(retry_after)}


def describe() -> dict[int | str, dict]:
    """The error answers for the OpenAPI file."""
    codes: dict[int, list[str]] = {}
    for code in get_args(Code):
        codes.setdefault(_STATUS[code][0], []).append(f"`{code}`")
    schema = {"$ref": "#/components/schemas/ProblemBody"}
    return {
        status: {"description": ", ".join(names), "content": {MEDIA_TYPE: {"schema": schema}}}
        for status, names in sorted(codes.items())
    }


def _answer(problem: Problem, scope: Scope) -> JSONResponse:
    scope.setdefault("state", {})["code"] = problem.body.code  # for the log
    return JSONResponse(
        problem.body.model_dump(exclude_none=True),
        problem.body.status,
        problem.headers,
        MEDIA_TYPE,
    )


TOO_LARGE = Problem("upload_too_large", "Send a shorter recording.")


class Guard:
    """Stop a too large upload, and give an unexpected error the usual shape.

    FastAPI's own `max_body_size` answers in plain text, and its error log may hold user text.
    """

    def __init__(self, app: ASGIApp, limit: int):
        self.app, self.limit = app, limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size = Headers(scope=scope).get("content-length", "")
        if size.isdecimal() and int(size) > self.limit:
            return await _answer(TOO_LARGE, scope)(scope, receive, send)
        seen, answered = 0, False

        async def count() -> Message:
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > self.limit:
                raise HTTPException(413)
            return message

        async def watch(message: Message) -> None:
            nonlocal answered
            answered = True
            await send(message)

        try:
            await self.app(scope, count, watch)
        except Exception as error:
            log.error("unexpected: %s", type(error).__name__)
            if answered:
                raise
            problem = Problem("internal_error", "Try again later.")
            await _answer(problem, scope)(scope, receive, send)


def add_handlers(app: FastAPI, max_upload_bytes: int) -> None:
    app.add_middleware(Guard, limit=max_upload_bytes)

    @app.exception_handler(Problem)
    async def problem(request: Request, error: Problem):
        return _answer(error, request.scope)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError):
        parts = sorted({str(e["loc"][-1]) for e in error.errors()})
        # The framework calls an empty field a missing one.
        if parts == ["text"] and isinstance(error.body, FormData) and "text" in error.body:
            return _answer(Problem("text_empty", TEXT_EMPTY), request.scope)
        problem = Problem("invalid_request", f"Missing or wrong: {', '.join(parts)}.")
        return _answer(problem, request.scope)

    @app.exception_handler(HTTPException)
    async def other(request: Request, error: HTTPException):
        if error.status_code == 413:
            return _answer(TOO_LARGE, request.scope)
        # A broken form is a 400 in the framework, and an invalid request here.
        status = 422 if error.status_code == 400 else error.status_code
        problem = Problem("invalid_request", f"{error.detail}.", status=status)
        return _answer(problem, request.scope)
