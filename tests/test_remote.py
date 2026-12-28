import io
import time

import httpx2
import pytest

from voishy.practice.remote import RemoteScorer
from voishy.problems import Problem

GOOD = {"total": 7.9, "words": [8.1], "sounds": [[["S", 8.1]]], "model": "fake"}


def scorer(answer):
    def handle(request):
        if isinstance(answer, Exception):
            raise answer
        return answer(request) if callable(answer) else answer

    return RemoteScorer("http://scorer:8000", httpx2.MockTransport(handle))


def problem(answer):
    with pytest.raises(Problem) as raised:
        scorer(answer).rate(io.BytesIO(b"sound"), "she")
    return raised.value


def test_a_rating_and_the_model_come_back():
    rating, model = scorer(httpx2.Response(200, json=GOOD)).rate(io.BytesIO(b"sound"), "she")
    assert (rating.total, rating.words, rating.sounds) == (7.9, [8.1], [[("S", 8.1)]])
    assert model == "fake"


def test_the_deadline_is_the_time_that_web_waits():
    seen = {}

    def look(request):
        seen.update(request.headers)
        return httpx2.Response(200, json=GOOD)

    scorer(look).rate(io.BytesIO(b"sound"), "she")
    assert abs(float(seen["x-deadline"]) - time.time() - 50) < 2


def test_a_problem_comes_back_whole():
    sent = Problem("unknown_words", "Not known.", words=["blorpt"])
    got = problem(httpx2.Response(422, json=sent.body))
    assert got.body == sent.body and got.headers == {}
    busy = httpx2.Response(503, json=Problem("server_busy", "x").body, headers={"retry-after": "4"})
    assert problem(busy).headers == {"Retry-After": "4"}


@pytest.mark.parametrize(
    "error", [httpx2.ConnectError("x"), httpx2.ReadTimeout("x"), httpx2.ReadError("x")]
)
def test_a_scorer_that_is_off_slow_or_stops_halfway_is_busy(error):
    got = problem(error)
    assert (got.body["code"], got.headers) == ("server_busy", {"Retry-After": "10"})


@pytest.mark.parametrize(
    "answer",
    [
        httpx2.Response(502, text="<html>"),
        httpx2.Response(200, json={}),
        httpx2.Response(200, json=[]),
        httpx2.Response(500, json={"code": "new_and_unheard"}),
    ],
)
def test_nonsense_is_an_internal_error(answer):
    assert problem(answer).body["code"] == "internal_error"


def test_the_status():
    ready = httpx2.Response(200, json={"ready": True, "model": "fake"})
    assert scorer(ready).status() == (True, "fake")
    for bad in (httpx2.ConnectError("x"), httpx2.Response(500, text="x")):
        assert scorer(bad).status() == (False, "unknown")


def test_unknown_words():
    assert scorer(httpx2.Response(200, json={"unknown": ["x"]})).unknown_words("x") == ["x"]
    broken = (
        httpx2.ConnectError("x"),
        httpx2.Response(502, text="x"),
        httpx2.Response(200, json=[]),
    )
    for answer in broken:
        with pytest.raises(Problem):
            scorer(answer).unknown_words("x")
