"""Check the request, ask the scorer, shape the answer."""

from typing import BinaryIO, cast, get_args

from django.apps import apps
from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from voishy.devices import accounts
from voishy.devices.models import Phone
from voishy.practice import serializers as shapes
from voishy.practice.apps import PracticeConfig
from voishy.practice.visitor import visitor
from voishy.problems import Code, Problem
from voishy.scorer.base import Rating
from voishy.words import Word, find_words

NEEDS_PRACTICE_BELOW = 6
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
        words = _check_text(text)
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
        return Response(_shape(rating, words, model))


class Health(APIView):
    authentication_classes = ()

    @extend_schema(
        summary="Is the model ready?", responses={200: shapes.Health, 503: shapes.Health}
    )
    def get(self, request: Request) -> Response:
        ready, model = _practice().scorer.status()
        body = {"status": "ok" if ready else "loading", "model": model}
        return Response(body, 200 if ready else 503)


def _check_text(text: str) -> list[Word]:
    words, most = find_words(text), settings.VOISHY["max_words"]
    if not words:
        raise Problem("text_empty", "Send the sentence that was read.")
    if len(words) > most or len(text) > settings.VOISHY["max_characters"]:
        raise Problem("text_too_long", f"Send at most {most} words.")
    return words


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
