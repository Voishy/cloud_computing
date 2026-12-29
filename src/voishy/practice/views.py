"""Check the request, ask the scorer, shape the answer."""

import re
from typing import BinaryIO, cast, get_args

from django.apps import apps
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from voishy.devices import accounts
from voishy.devices.models import Phone
from voishy.practice import history
from voishy.practice import serializers as shapes
from voishy.practice.apps import PracticeConfig
from voishy.practice.report import NEEDS_PRACTICE_BELOW, report
from voishy.practice.visitor import visitor
from voishy.problems import Code, Problem
from voishy.scorer.base import Rating
from voishy.words import Word, check_text

# The model did no work for these, so they do not count.
ERRORS = [code for code in get_args(Code) if code != "not_found"]
FREE = ("not_wav", "recording_too_long", "server_busy")


def _practice() -> PracticeConfig:
    return cast(PracticeConfig, apps.get_app_config("practice"))


class Scores(APIView):
    @extend_schema(
        summary="Score one recorded sentence",
        request={"multipart/form-data": shapes.Sentence},
        responses={200: shapes.Scores, **shapes.problems(*ERRORS), **shapes.NO_SIZE},
    )
    def post(self, request: Request) -> Response:
        audio, text = request.FILES.get("audio"), request.POST.get("text")
        if audio is None or audio.file is None or text is None:
            raise Problem("invalid_request", "Send audio and text.")
        words, place = check_text(text), _place(request)
        phone, limiter, address = cast(Phone, request.user), _practice().limiter, visitor(request)
        if (wait := accounts.take_turn(phone)) is not None:
            raise Problem("too_many_requests", "This phone is done for today.", retry_after=wait)
        if (wait := limiter.take(address)) is not None:
            accounts.give_turn_back(phone)
            detail = "The limit for this address or for today is reached."
            raise Problem("too_many_requests", detail, retry_after=wait)
        try:
            rating, model = _practice().scorer.rate(cast(BinaryIO, audio.file), text)
        except Problem as problem:
            if problem.body["code"] in FREE:
                limiter.give_back(address)
                accounts.give_turn_back(phone)
            raise
        history.remember(phone, rating, model, text, words, place)
        return Response(_shape(rating, words, model))


class Report(APIView):
    @extend_schema(
        summary="How this phone is doing",
        description="Weeks start on Monday, in UTC. The scores are beta, and the app must say so.",
        responses={200: shapes.Report, **shapes.problems(*shapes.USUAL_ERRORS)},
    )
    def get(self, request: Request) -> Response:
        return Response(report(cast(Phone, request.user)))


class Health(APIView):
    authentication_classes = ()

    @extend_schema(
        summary="Is the model ready?", responses={200: shapes.Health, 503: shapes.Health}
    )
    def get(self, request: Request) -> Response:
        ready, model = _practice().scorer.status()
        body = {"status": "ok" if ready else "loading", "model": model}
        return Response(body, 200 if ready else 503)


def _place(request: Request) -> tuple[int, int] | None:
    """The article and the number of the sentence, if the text comes from one."""
    parts = [request.POST.get(name) for name in ("article", "sentence")]
    if parts == [None, None]:
        return None
    if not all(re.fullmatch("[0-9]{1,18}", part or "") for part in parts):
        raise Problem("invalid_request", "Send article and sentence as whole numbers, or neither.")
    return int(cast(str, parts[0])), int(cast(str, parts[1]))


def _shape(rating: Rating, words: list[Word], model: str) -> dict:
    return {
        "score": round(rating.total, 1),
        "words": [
            {
                "text": word.text,
                "start": word.start,
                "end": word.end,
                "score": round(score, 1),
                "needs_practice": score < NEEDS_PRACTICE_BELOW,
                "sounds": [{"sound": name, "score": round(s, 1)} for name, s in sounds],
            }
            for word, score, sounds in zip(words, rating.words, rating.sounds, strict=True)
        ],
        "model": model,
    }
