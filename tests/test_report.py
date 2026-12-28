from datetime import UTC, datetime, timedelta

import pytest
from django.utils import timezone
from test_history import read
from test_scores import ask, code

from voishy.articles import texts
from voishy.devices.models import Phone
from voishy.practice.models import Practice, PractisedWord

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)  # a Wednesday


@pytest.fixture
def now(monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: NOW)


def practise(score=8.0, at=NOW, words=(), phone=None):
    phone = phone or Phone.objects.get()
    practice = Practice.objects.create(phone=phone, at=at, score=score, model="fake")
    for word, points in words:
        PractisedWord.objects.create(practice=practice, word=word, score=points)


def test_the_report_of_a_new_phone_is_empty_not_an_error(client, now):
    report = client.get("/v1/report").json()
    assert report.pop("weeks")[-1] == {"start": "2026-12-28", "practices": 0, "score": None}
    assert report == {"beta": True, "practices": 0, "finished_articles": [], "words": []}


def test_the_weeks_of_the_report(client, now):
    monday = datetime(2026, 12, 28, tzinfo=UTC)
    practise(4.0, monday - timedelta(seconds=1))
    practise(8.0, monday)
    practise(7.05, monday)
    practise(1.0, monday - timedelta(weeks=11, seconds=1))  # too old for the weeks
    practise(2.0, monday - timedelta(weeks=11))
    report = client.get("/v1/report").json()
    assert report["practices"] == 5
    assert len(report["weeks"]) == 12
    assert report["weeks"][0] == {"start": "2026-10-12", "practices": 1, "score": 2.0}
    assert report["weeks"][-2:] == [
        {"start": "2026-12-21", "practices": 1, "score": 4.0},
        {"start": "2026-12-28", "practices": 2, "score": 7.5},
    ]


def test_an_article_is_finished_when_every_sentence_was_scored(client, shore):
    def finished():
        return client.get("/v1/report").json()["finished_articles"]

    read(client, shore)
    assert finished() == []
    read(client, shore, 2, "By the sea.")
    assert finished() == [shore.pk]
    texts.write(shore, ["She sells shells.", "By the sea.", "New."])
    assert finished() == []
    texts.write(shore, ["By the sea."])
    assert finished() == [shore.pk]
    shore.published = False
    shore.save()
    assert finished() == []


def test_the_ten_words(client, now):
    practise(words=[("sea", 4.0), ("sea", 5.0), ("fine", 6.0), ("up", 5.0), ("up", 9.0)])
    practise(words=[("old", 1.0)], at=NOW - timedelta(weeks=12))
    words = client.get("/v1/report").json()["words"]
    assert words == [{"word": "sea", "score": 4.5, "times": 2}]
    practise(words=[(f"word{i:02}", 2 + i / 10) for i in range(12)])
    words = client.get("/v1/report").json()["words"]
    assert [w["word"] for w in words] == [f"word{i:02}" for i in range(10)]


def test_two_phones_cannot_see_each_other(client, register, shore):
    read(client, shore)
    read(client, shore, 2, "By the sea.")
    report = register("another-phone").get("/v1/report").json()
    assert (report["practices"], report["finished_articles"], report["words"]) == (0, [], [])


def test_the_admin_sees_the_same_report(admin, client, shore):
    read(client, shore)
    page = admin.get(f"/admin/devices/phone/{Phone.objects.get().pk}/change/").content.decode()
    assert "beta" in page and "shells" in page and "4.2" in page


def test_the_report_needs_a_key(web):
    assert code(web.get("/v1/report")) == (401, "device_unknown")
    assert ask(web).status_code == 401
