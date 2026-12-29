"""The scorer service, seen from `web`."""

import time
from typing import BinaryIO

import httpx2

from voishy.problems import USUAL, Problem
from voishy.scorer.base import Rating


class RemoteScorer:
    """Raises only `Problem`, whatever goes wrong on the way."""

    def __init__(self, url: str, transport: httpx2.BaseTransport | None = None, patience=50.0):
        self._patience = patience
        self._http = httpx2.Client(
            base_url=url,
            transport=transport,
            timeout=httpx2.Timeout(patience, connect=2),
            # A kept connection can be closed by the other side just when it is used again.
            limits=httpx2.Limits(max_keepalive_connections=0),
        )

    def rate(self, file: BinaryIO, text: str) -> tuple[Rating, str]:
        """The rating, and the name of the model that made it."""
        try:
            answer = self._http.post(
                "/internal/rate",
                files={"audio": ("recording.wav", file, "audio/wav")},
                data={"text": text},
                headers={"X-Deadline": str(time.time() + self._patience)},
            )
        except httpx2.TransportError:
            raise Problem("server_busy", "The model does not answer.", retry_after=10) from None
        try:
            body = answer.json()
            if answer.status_code != 200:
                raise _problem(body, answer.headers.get("Retry-After"))
            sounds = [[(name, score) for name, score in word] for word in body["sounds"]]
            return Rating(body["total"], body["words"], sounds), body["model"]
        except (ValueError, KeyError, TypeError):
            raise Problem("internal_error", "Try again later.") from None

    def unknown_words(self, text: str) -> list[str]:
        """The words of this text that cannot be scored."""
        try:
            answer = self._http.post("/internal/words", data={"text": text}, timeout=5)
            return answer.json()["unknown"]
        except (httpx2.TransportError, ValueError, KeyError, TypeError):
            raise Problem("server_busy", "The scorer does not answer.") from None

    def status(self) -> tuple[bool, str]:
        """Is the model ready, and what is its name?"""
        try:
            body = self._http.get("/internal/status", timeout=2).json()
            return body["ready"], body["model"]
        except (httpx2.TransportError, ValueError, KeyError, TypeError):
            return False, "unknown"


def _problem(body: dict, wait: str | None) -> Problem:
    if body["code"] not in USUAL:
        raise KeyError
    return Problem(
        body["code"],
        body["detail"],
        status=body["status"],
        words=body.get("words"),
        retry_after=int(wait) if wait else None,
    )
