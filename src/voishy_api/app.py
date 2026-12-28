"""The web part: check the request, ask the scorer, shape the answer."""

import logging
import os
import shutil
import signal
import threading
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, BinaryIO

import numpy as np
import soundfile as sf
from anyio import from_thread, move_on_after
from fastapi import FastAPI, Form, Request, Response, UploadFile

from voishy.practice.limits import Limiter
from voishy.scorer.base import Rating, Scorer, Unclear, UnknownWords
from voishy.scorer.desk import Busy, Turnstile
from voishy.words import Word, find_words
from voishy_api.errors import TEXT_EMPTY, Problem, ProblemBody, add_handlers, describe
from voishy_api.schemas import Health, Scores, SoundScore, WordScore
from voishy_api.settings import Settings

NEEDS_PRACTICE_BELOW = 6
# Others are no speech recordings, and an odd rate makes the conversion to 16 kHz very slow.
RATES = range(8_000, 48_001)
BUSY_SECONDS = 10
log = logging.getLogger("voishy")


def _check_text(text: str, settings: Settings) -> list[Word]:
    words = find_words(text)
    if not words:
        raise Problem("text_empty", TEXT_EMPTY)
    if len(words) > settings.max_words or len(text) > settings.max_characters:
        raise Problem("text_too_long", f"Send at most {settings.max_words} words.")
    return words


def _check_recording(file: BinaryIO, settings: Settings) -> None:
    try:
        about = sf.info(file)
    except (sf.LibsndfileError, ValueError):
        about = None
    file.seek(0)
    usable = about and about.format in ("WAV", "WAVEX")
    if not (about and usable and about.samplerate in RATES and about.channels <= 2):
        raise Problem("not_wav", "Send WAV, 8 to 48 kHz, mono or stereo.")
    if about.frames > settings.max_seconds * about.samplerate:
        raise Problem("recording_too_long", f"Send at most {settings.max_seconds:g} seconds.")
    if about.subtype in ("FLOAT", "DOUBLE"):  # only these can hold NaN or infinity
        usable = np.isfinite(sf.read(file)[0]).all()
        file.seek(0)
        if not usable:
            raise Problem("not_wav", "The recording holds values that are no sound.")


async def _has_left(request: Request) -> bool:
    # Not `request.is_disconnected()`: behind a middleware it always answers no.
    with move_on_after(0.05):
        return (await request.receive())["type"] == "http.disconnect"
    return False


def _ask(scorer: Scorer, file: BinaryIO, text: str) -> Rating:
    with TemporaryDirectory() as folder:
        wav = Path(folder) / "recording.wav"
        with wav.open("wb") as copy:
            shutil.copyfileobj(file, copy)
        try:
            return scorer.score(wav, text)
        except UnknownWords as error:
            detail = "The dictionary does not have these words."
            raise Problem("unknown_words", detail, words=error.words) from None
        except Unclear:
            detail = "The recording does not match the text. Record it again."
            raise Problem("recording_unclear", detail) from None
        except Exception as error:  # noqa: BLE001 - its message may hold the user's text
            log.error("scorer failed: %s", type(error).__name__)
            raise Problem("internal_error", "Try again later.") from None


def _shape(rating: Rating, words: list[Word], model: str) -> Scores:
    return Scores(
        score=round(rating.total, 1),
        words=[
            WordScore(
                text=word.text,
                start=word.start,
                end=word.end,
                score=round(score, 1),
                needs_practice=score < NEEDS_PRACTICE_BELOW,
                sounds=[SoundScore(sound=name, score=round(s, 1)) for name, s in sounds],
            )
            for word, score, sounds in zip(words, rating.words, rating.sounds, strict=True)
        ],
        model=model,
    )


def _load(scorer: Scorer, ready: threading.Event) -> None:
    started = time.monotonic()
    try:
        scorer.load()
    except Exception:
        # Without a model the server is useless. Stop it, so that Docker starts it again.
        log.exception("the model could not be loaded")
        os.kill(os.getpid(), signal.SIGTERM)
        return
    log.info("model %s loaded in %.1f s", scorer.model, time.monotonic() - started)
    ready.set()


def create_app(scorer: Scorer, settings: Settings | None = None) -> FastAPI:
    limits = settings or Settings()
    limiter = Limiter(limits.per_minute, limits.per_day, limits.total_per_day)
    turnstile, ready = Turnstile(limits.waiting), threading.Event()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        loading = threading.Thread(target=_load, args=(scorer, ready), daemon=True)
        loading.start()
        loading.join(0.2)  # a fake scorer is ready before the first request
        yield

    app = FastAPI(
        title="Voishy scoring API",
        version="1.0.0",
        description="Scores how one English sentence was said. Nothing is stored.",
        separate_input_output_schemas=False,
        lifespan=lifespan,
    )
    add_handlers(app, limits.max_upload_bytes)

    @app.middleware("http")
    async def log_scores(request: Request, call_next: Callable):
        started = time.monotonic()
        response = await call_next(request)
        if request.url.path == "/v1/scores":
            code = getattr(request.state, "code", "ok")
            took = time.monotonic() - started
            log.info("scores %d %s %.1f s", response.status_code, code, took)
        return response

    @app.get("/health", summary="Is the model ready?", responses={503: {"model": Health}})
    def health(response: Response) -> Health:
        if not ready.is_set():
            response.status_code = 503
        return Health(status="ok" if ready.is_set() else "loading", model=scorer.model)

    @app.post("/v1/scores", summary="Score one recorded sentence", responses=describe())
    def scores(request: Request, audio: UploadFile, text: Annotated[str, Form()]) -> Scores:
        words = _check_text(text, limits)
        _check_recording(audio.file, limits)
        if not ready.is_set():
            raise Problem("server_busy", "The model is loading.", retry_after=BUSY_SECONDS)
        try:
            with turnstile.place():
                # Behind a proxy, uvicorn puts the real address here, if it trusts the proxy.
                wait = limiter.take(request.client.host if request.client else "unknown")
                if wait is not None:
                    detail = "The limit for this address or for today is reached."
                    raise Problem("too_many_requests", detail, retry_after=wait)
                with turnstile.turn():
                    if from_thread.run(_has_left, request):
                        raise Problem("invalid_request", "The visitor has left.")
                    rating = _ask(scorer, audio.file, text)
        except Busy:
            detail = "Others are being scored."
            raise Problem("server_busy", detail, retry_after=BUSY_SECONDS) from None
        return _shape(rating, words, scorer.model)

    make_schema = app.openapi

    def openapi() -> dict:
        schema = make_schema()
        schema["components"]["schemas"]["ProblemBody"] = ProblemBody.model_json_schema()
        return schema

    app.openapi = openapi
    return app
