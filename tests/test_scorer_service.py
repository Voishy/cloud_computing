import time

import pytest
from conftest import make_audio
from django.apps import apps
from django.urls import Resolver404, resolve

from voishy.scorer.base import FakeScorer
from voishy.scorer.desk import Desk

pytestmark = pytest.mark.urls("voishy.scorer_urls")


@pytest.fixture(autouse=True)
def desk(monkeypatch):
    desk = Desk(FakeScorer(), waiting=2)
    monkeypatch.setattr(apps.get_app_config("scorer"), "desk", desk, raising=False)
    desk.start()
    return desk


def rate(web, text="she", deadline=None, **parts):
    headers = {"x-deadline": str(time.time() + 60) if deadline is None else deadline}
    files = {"audio": ("recording.wav", make_audio())}
    options = {"files": files, "data": {"text": text}} | parts
    return web.post("/internal/rate", headers=headers, **options)


def test_a_rating_travels_whole(web):
    answer = rate(web)
    assert answer.status_code == 200
    assert answer.json() == {
        "total": 7.9,
        "words": [8.1],
        "sounds": [[["S", 8.1], ["IY", 8.1]]],
        "model": "fake",
    }


def test_a_refusal_travels_as_a_problem(web):
    answer = rate(web, "she blorpt")
    assert (answer.status_code, answer.json()["code"]) == (422, "unknown_words")
    assert answer.json()["words"] == ["blorpt"]


@pytest.mark.parametrize("deadline", ["", "soon", "nan"])
def test_a_wrong_deadline_is_an_invalid_request(web, deadline):
    answer = rate(web, deadline=deadline)
    assert (answer.status_code, answer.json()["code"]) == (422, "invalid_request")


@pytest.mark.parametrize(
    "missing", [{"files": None}, {"data": None}, {"files": None, "data": None, "json": [1]}]
)
def test_a_missing_part_is_an_invalid_request(web, missing):
    answer = rate(web, **missing)
    assert (answer.status_code, answer.json()["code"]) == (422, "invalid_request")


def test_the_status_names_the_model(web, monkeypatch):
    assert web.get("/internal/status").json() == {"ready": True, "model": "fake"}
    monkeypatch.setattr(Desk, "ready", False)
    answer = web.get("/internal/status")
    assert (answer.status_code, answer.json()["ready"]) == (200, False)


def test_the_app_cannot_reach_these_paths():
    with pytest.raises(Resolver404):
        resolve("/internal/rate", "voishy.web_urls")


def test_unknown_words_need_no_loaded_model_and_no_place(web, monkeypatch):
    class Loading(FakeScorer):
        def load(self):
            time.sleep(1)

    desk = Desk(Loading(), waiting=0)
    monkeypatch.setattr(apps.get_app_config("scorer"), "desk", desk)
    desk.start()
    answer = web.post("/internal/words", data={"text": "She\nblorpt"})
    assert (desk.ready, answer.status_code, answer.json()) == (False, 200, {"unknown": ["blorpt"]})
    assert web.post("/internal/words").json()["code"] == "invalid_request"
