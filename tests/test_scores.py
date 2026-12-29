import logging
import threading

import httpx2
import pytest
from conftest import make_audio
from django.apps import apps
from django.core.files import uploadedfile
from django.db import connection

from voishy.practice.remote import RemoteScorer
from voishy.scorer.base import FakeScorer, Rating


class Answers(FakeScorer):
    def __init__(self, answer):
        self.answer, self.texts = answer, []

    def score(self, wav, text):
        self.texts.append(text)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def ask(web, text="secret sentence", audio=None, **options):
    files = {"audio": ("recording.wav", make_audio() if audio is None else audio)}
    return web.post("/v1/scores", **{"files": files, "data": {"text": text}} | options)


def code(answer):
    return answer.status_code, answer.json()["code"]


def test_a_word_just_below_six_still_needs_practice(serve):
    word = ask(serve(Answers(Rating(7.94, [5.96], [[("S", 5.0)]]))), "sea").json()["words"][0]
    assert word["score"] == 6.0 and word["needs_practice"] is True


@pytest.mark.parametrize("text", ["Let’s re-do SEA!", "😀 she", "she\r\nsells", "she\nsells"])
def test_the_text_reaches_the_model_unchanged(serve, text):
    scorer = Answers(RuntimeError())
    ask(serve(scorer), text)
    assert scorer.texts == [text]


def test_an_error_in_the_model_tells_nothing(serve, caplog):
    answer = ask(serve(Answers(RuntimeError("secret text"))))
    assert code(answer) == (500, "internal_error")
    assert "secret" not in answer.text and "secret" not in caplog.text


def test_any_unexpected_error_has_the_usual_shape(serve, caplog):
    one_word_too_many = Rating(5, [5, 5], [[("S", 5)], [("S", 5)]])
    assert code(ask(serve(Answers(one_word_too_many)), "sea")) == (500, "internal_error")
    assert "ValueError" in caplog.text


@pytest.mark.parametrize(("path", "status"), [("/nothing", 404), ("/v1/scores", 405)])
def test_other_paths_answer_in_the_same_shape(client, path, status):
    assert code(client.get(path)) == (status, "invalid_request")


@pytest.mark.parametrize("text", ["", " "])
def test_no_text_at_all_is_empty_like_only_spaces(client, text):
    assert code(ask(client, text)) == (422, "text_empty")


def test_a_json_body_is_an_invalid_request(client):
    assert code(client.post("/v1/scores", json=["she"])) == (422, "invalid_request")


def test_a_large_recording_never_touches_the_disk(client, monkeypatch):
    def refuse(*args, **options):
        raise AssertionError("web wrote a file")

    monkeypatch.setattr(uploadedfile.tempfile, "NamedTemporaryFile", refuse)
    large = make_audio(seconds=15, rate=48_000, channels=2)
    assert len(large) > 2_800_000 and ask(client, audio=large).status_code == 200


def test_too_many_requests_and_a_forged_address(serve):
    web = serve(per_minute=2)
    answers = [ask(web, headers={"x-forwarded-for": f"9.9.9.{i}"}) for i in range(3)]
    assert [a.status_code for a in answers] == [200, 200, 429]
    assert code(answers[2]) == (429, "too_many_requests")
    assert 0 < int(answers[2].headers["retry-after"]) <= 60


@pytest.mark.parametrize(
    ("text", "audio", "status"),
    [("...", None, 422), ("she", b"no sound", 415), ("she", make_audio(seconds=15.1), 422)],
)
def test_a_mistake_does_not_cost_a_turn(serve, text, audio, status):
    web = serve(per_minute=1)
    assert ask(web, text, audio).status_code == status
    assert ask(web).status_code == 200


@pytest.mark.parametrize("text", ["this is unclear", "she blorpt", "she crash"])
def test_work_of_the_model_costs_a_turn(serve, text):
    class Crashing(FakeScorer):
        def score(self, wav, text):
            return 1 / 0 if "crash" in text else super().score(wav, text)

    web = serve(Crashing(), per_minute=1)
    assert ask(web, text).status_code in (422, 500)
    assert ask(web).status_code == 429


@pytest.mark.django_db(transaction=True)  # the second thread has a connection of its own
def test_a_full_queue_is_busy_and_costs_no_turn(serve):
    class Blocked(FakeScorer):
        started, gate = threading.Event(), threading.Event()

        def score(self, wav, text):
            self.started.set()
            self.gate.wait(10)
            return super().score(wav, text)

    scorer = Blocked()
    web = serve(scorer, waiting=0, per_minute=2)

    def ask_and_leave():
        ask(web)
        connection.close()

    first = threading.Thread(target=ask_and_leave)
    first.start()
    assert scorer.started.wait(10)
    for _ in range(3):
        assert code(ask(web)) == (503, "server_busy")
    scorer.gate.set()
    first.join()
    assert ask(web).status_code == 200


def test_a_scorer_that_is_off_costs_no_turn(serve, monkeypatch):
    web = serve(per_minute=1)
    practice = apps.get_app_config("practice")
    works = practice.scorer

    def off(request):
        raise httpx2.ConnectError("off")

    practice.scorer = RemoteScorer("http://scorer", httpx2.MockTransport(off))
    answer = ask(web)
    assert code(answer) == (503, "server_busy") and int(answer.headers["retry-after"]) > 0
    health = web.get("/health")
    assert (health.status_code, health.json()) == (503, {"status": "loading", "model": "unknown"})
    practice.scorer = works
    assert ask(web).status_code == 200


def test_the_server_says_when_the_model_is_loaded(serve):
    class Slow(FakeScorer):
        gate = threading.Event()

        def load(self):
            self.gate.wait(10)

    web = serve(Slow())
    assert (web.get("/health").status_code, web.get("/health").json()["status"]) == (503, "loading")
    assert code(ask(web)) == (503, "server_busy")
    Slow.gate.set()
    for _ in range(500):
        if web.get("/health").status_code == 200:
            break
    assert ask(web).status_code == 200


def test_logs_name_every_kind_of_answer_but_no_text_and_no_address(client, caplog):
    caplog.set_level(logging.DEBUG)
    proxy = {"x-forwarded-for": "203.0.113.9"}
    ask(client, headers=proxy)
    ask(client, "secret blorpt", headers=proxy)
    client.post("/v1/scores")
    ask(client, audio=b"0" * 3_100_000)
    lines = [r.getMessage() for r in caplog.records if r.name == "voishy"]
    for expected in ("200 ok", "422 unknown_words", "422 invalid_request", "413 upload_too_large"):
        assert any(f"scores {expected}" in line for line in lines), expected
    assert "secret" not in str(lines) and "203.0.113" not in str(lines)


@pytest.mark.parametrize("wanted", ["application/xml", "text/html", "nonsense"])
def test_the_answer_is_json_whatever_the_client_wants(client, wanted):
    assert ask(client, headers={"accept": wanted}).status_code == 200
    assert client.get("/health", headers={"accept": wanted}).status_code == 200
