"""One recording at a time, in the order in which they came."""

import logging
import os
import shutil
import signal
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

import numpy as np
import soundfile as sf
from django.conf import settings

from voishy.problems import Problem
from voishy.scorer.base import Rating, Scorer, Unclear, UnknownWords

# Others are no speech recordings, and an odd rate makes the conversion to 16 kHz very slow.
RATES = range(8_000, 48_001)
BUSY_SECONDS = 10
log = logging.getLogger("voishy")


class Busy(Exception):
    """Every place in the queue is taken."""


class Turnstile:
    def __init__(self, waiting: int):
        self._places = threading.BoundedSemaphore(1 + waiting)
        self._turn = threading.Lock()

    @contextmanager
    def place(self) -> Iterator[None]:
        """A place in the queue, or `Busy` at once."""
        if not self._places.acquire(blocking=False):
            raise Busy
        try:
            yield
        finally:
            self._places.release()

    @contextmanager
    def turn(self) -> Iterator[None]:
        """Wait until nobody else is being scored."""
        with self._turn:
            yield


class Desk:
    """Takes a recording and gives a rating, or raises a `Problem`. Nothing else comes out."""

    def __init__(self, scorer: Scorer, waiting: int):
        self._scorer, self._turnstile = scorer, Turnstile(waiting)
        self._loaded = threading.Event()

    @property
    def model(self) -> str:
        return self._scorer.model

    @property
    def ready(self) -> bool:
        return self._loaded.is_set()

    def start(self) -> None:
        """Load the model in the background. A fake one is ready before this returns."""
        loading = threading.Thread(target=self._load, daemon=True)
        loading.start()
        loading.join(0.2)

    def unknown_words(self, text: str) -> list[str]:
        return self._scorer.unknown_words(text)

    def rate(self, file: BinaryIO, text: str, deadline: float) -> Rating:
        """After `deadline`, a `time.time()` value, nobody waits for the answer any more."""
        _check(file)  # needs no place, so a bad file never holds up others
        if not self.ready:
            raise _busy("The model is loading.")
        try:
            with self._turnstile.place(), self._turnstile.turn():
                if time.time() > deadline:
                    raise _busy("The time for this recording is over.")
                return self._ask(file, text)
        except Busy:
            raise _busy("Others are being scored.") from None

    def _load(self) -> None:
        started = time.monotonic()
        try:
            self._scorer.load()
        except Exception:
            # Without a model the service is useless. Stop it, so that it is started again.
            log.exception("the model could not be loaded")
            os.kill(os.getpid(), signal.SIGTERM)
            return
        log.info("model %s loaded in %.1f s", self.model, time.monotonic() - started)
        self._loaded.set()

    def _ask(self, file: BinaryIO, text: str) -> Rating:
        with TemporaryDirectory() as folder:  # in memory, see compose
            wav = Path(folder) / "recording.wav"
            with wav.open("wb") as copy:
                shutil.copyfileobj(file, copy)
            try:
                return self._scorer.score(wav, text)
            except UnknownWords as error:
                detail = "The dictionary does not have these words."
                raise Problem("unknown_words", detail, words=error.words) from None
            except Unclear:
                detail = "The recording does not match the text. Record it again."
                raise Problem("recording_unclear", detail) from None
            except Exception as error:  # noqa: BLE001 - its message may hold the user's text
                log.error("scorer failed: %s", type(error).__name__)
                raise Problem("internal_error", "Try again later.") from None


def _busy(detail: str) -> Problem:
    return Problem("server_busy", detail, retry_after=BUSY_SECONDS)


def _check(file: BinaryIO) -> None:
    longest = settings.VOISHY["max_seconds"]
    try:
        about = sf.info(file)
    except (sf.LibsndfileError, ValueError):
        about = None
    file.seek(0)
    usable = about and about.format in ("WAV", "WAVEX")
    if not (about and usable and about.samplerate in RATES and about.channels <= 2):
        raise Problem("not_wav", "Send WAV, 8 to 48 kHz, mono or stereo.")
    if about.frames > longest * about.samplerate:
        raise Problem("recording_too_long", f"Send at most {longest} seconds.")
    if about.subtype in ("FLOAT", "DOUBLE"):  # only these can hold NaN or infinity
        usable = np.isfinite(sf.read(file)[0]).all()
        file.seek(0)
        if not usable:
            raise Problem("not_wav", "The recording holds values that are no sound.")
