"""What `web` asks. The errors have the same shape as those for the app."""

import math
from typing import BinaryIO, cast

from django.apps import apps
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from voishy.problems import Problem
from voishy.scorer.desk import Desk


def _desk() -> Desk:
    return apps.get_app_config("scorer").desk  # type: ignore[attr-defined]


class Rate(APIView):
    authentication_classes = ()

    def post(self, request: Request) -> Response:
        audio, text = request.FILES.get("audio"), request.POST.get("text")
        try:
            deadline = float(request.headers.get("X-Deadline", ""))
        except ValueError:
            deadline = math.nan
        if audio is None or audio.file is None or text is None or math.isnan(deadline):
            raise Problem("invalid_request", "Send audio, text and X-Deadline.")
        rating = _desk().rate(cast(BinaryIO, audio.file), text, deadline)
        return Response(
            {
                "total": rating.total,
                "words": rating.words,
                "sounds": rating.sounds,
                "model": _desk().model,
            }
        )


class Status(APIView):
    authentication_classes = ()

    def get(self, request: Request) -> Response:
        return Response({"ready": _desk().ready, "model": _desk().model})


class Words(APIView):
    authentication_classes = ()

    def post(self, request: Request) -> Response:
        text = request.POST.get("text")
        if text is None:
            raise Problem("invalid_request", "Send text.")
        return Response({"unknown": _desk().unknown_words(text)})
