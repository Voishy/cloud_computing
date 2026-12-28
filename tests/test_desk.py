import io
import logging
import signal
import threading
import time

import numpy as np
import pytest
import soundfile as sf
from conftest import make_audio

from voishy.problems import Problem
from voishy.scorer import desk as module
from voishy.scorer.base import FakeScorer, Rating
from voishy.scorer.desk import Desk


class Watched(FakeScorer):
    """Remembers what it did, and can be held in the middle of its work."""

    def __init__(self, answer=None, held=False):
        self.answer, self.texts, self.together, self.most = answer, [], 0, 0
        self.started, self.gate = threading.Event(), threading.Event()
        if not held:
            self.gate.set()

    def score(self, wav, text):
        self.wav = wav
        self.texts.append(text)
        self.together += 1
        self.most = max(self.most, self.together)
        self.started.set()
        self.gate.wait(10)
        time.sleep(0.01)
        self.together -= 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer or super().score(wav, text)


def open_desk(scorer, waiting=2):
    desk = Desk(scorer, waiting)
    desk.start()
    return desk


def ask(desk, text="she sells", audio=None, seconds=60.0):
    file = io.BytesIO(make_audio() if audio is None else audio)
    return desk.rate(file, text, time.time() + seconds)


def code(*args, **options):
    with pytest.raises(Problem) as problem:
        ask(*args, **options)
    return problem.value.body["code"]


def with_value(value):
    file = io.BytesIO()
    samples = np.array([0.0, value, 0.0] * 1000)
    sf.write(file, samples, 16000, format="WAV", subtype="FLOAT")
    return file.getvalue()


def test_a_good_recording_is_rated():
    rating = ask(open_desk(FakeScorer()))
    assert (rating.total, rating.words) == (7.9, [8.1, 8.1])


@pytest.mark.parametrize(
    ("audio", "expected"),
    [
        (b"", "not_wav"),
        (b"this is not audio", "not_wav"),
        (make_audio(kind="FLAC"), "not_wav"),
        (make_audio(seconds=0.001, rate=1_000_003), "not_wav"),
        (make_audio(channels=3), "not_wav"),
        (with_value(np.nan), "not_wav"),
        (with_value(np.inf), "not_wav"),
        (make_audio(seconds=15.1), "recording_too_long"),
    ],
)
def test_an_unusable_recording_never_reaches_the_model(audio, expected):
    scorer = Watched()
    assert code(open_desk(scorer), audio=audio) == expected
    assert scorer.texts == []


def test_the_two_refusals_of_the_model():
    desk = open_desk(FakeScorer())
    assert code(desk, "this is unclear") == "recording_unclear"
    with pytest.raises(Problem) as problem:
        ask(desk, "she blorpt")
    assert problem.value.body["words"] == ["blorpt"]


def test_work_whose_time_is_over_is_never_started():
    scorer = Watched()
    assert code(open_desk(scorer), seconds=-1) == "server_busy"
    assert scorer.texts == []


def test_time_that_runs_out_in_the_queue_counts_too():
    scorer = Watched(held=True)
    desk = open_desk(scorer)
    first = threading.Thread(target=ask, args=(desk, "first"))
    first.start()
    assert scorer.started.wait(10)
    late = threading.Thread(target=code, args=(desk, "late"), kwargs={"seconds": 0.2})
    late.start()
    time.sleep(0.4)
    scorer.gate.set()
    first.join()
    late.join()
    assert scorer.texts == ["first"]


def test_a_full_queue_is_busy_at_once_but_still_checks_the_recording():
    scorer = Watched(held=True)
    desk = open_desk(scorer, waiting=0)
    first = threading.Thread(target=ask, args=(desk,))
    first.start()
    assert scorer.started.wait(10)
    with pytest.raises(Problem) as problem:
        ask(desk)
    assert problem.value.body["code"] == "server_busy"
    assert problem.value.headers == {"Retry-After": "10"}
    assert code(desk, audio=b"") == "not_wav"
    scorer.gate.set()
    first.join()
    assert ask(desk).total == 7.9


def test_two_recordings_are_never_rated_together():
    scorer = Watched()
    desk = open_desk(scorer)
    visitors = [threading.Thread(target=ask, args=(desk,)) for _ in range(3)]
    for visitor in visitors:
        visitor.start()
    for visitor in visitors:
        visitor.join()
    assert len(scorer.texts) == 3 and scorer.most == 1


def test_busy_until_the_model_is_loaded():
    class Slow(FakeScorer):
        gate = threading.Event()

        def load(self):
            self.gate.wait(10)

    desk = open_desk(Slow())
    assert not desk.ready and code(desk) == "server_busy"
    Slow.gate.set()
    for _ in range(200):
        if desk.ready:
            break
        time.sleep(0.01)
    assert desk.ready and ask(desk).total == 7.9


@pytest.mark.parametrize("ending", [Rating(5, [5], [[("S", 5)]]), RuntimeError("secret text")])
def test_the_recording_is_deleted_after_every_answer(ending):
    scorer = Watched(ending)
    try:
        ask(open_desk(scorer), "sea")
    except Problem:
        pass
    assert scorer.texts and not scorer.wav.exists()


def test_an_error_in_the_model_tells_nothing(caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(Problem) as problem:
        ask(open_desk(Watched(RuntimeError("secret text"))), "sea")
    assert problem.value.body["code"] == "internal_error"
    assert "secret" not in str(problem.value.body) + caplog.text
    assert "RuntimeError" in caplog.text


def test_a_model_that_cannot_load_stops_the_process(monkeypatch):
    class Broken(FakeScorer):
        def load(self):
            raise OSError("no such file")

    stopped = threading.Event()
    signals = []
    monkeypatch.setattr(module.os, "kill", lambda _, sent: (signals.append(sent), stopped.set()))
    desk = open_desk(Broken())
    assert stopped.wait(10)
    assert signals == [signal.SIGTERM] and not desk.ready
