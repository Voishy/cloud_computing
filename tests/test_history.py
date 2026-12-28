import logging
import threading

import pytest
from django.db import DatabaseError, connection, transaction
from test_scores import ask, code

from voishy.articles import texts
from voishy.devices import accounts
from voishy.devices.models import Phone
from voishy.practice.models import Practice, PractisedWord
from voishy.scorer.base import FakeScorer


def read(client, article, number=1, text="She sells shells."):
    data = {"text": text, "article": str(article.pk), "sentence": str(number)}
    return ask(client, text, data=data)


def test_a_score_for_an_article_is_stored_with_its_words(client, shore):
    assert read(client, shore).status_code == 200
    practice = Practice.objects.get()
    assert (practice.score, practice.model) == (7.9, "fake")
    assert practice.phone == Phone.objects.get()
    assert practice.sentence == shore.sentences.get(number=1)
    words = PractisedWord.objects.order_by("pk").values_list("word", "score")
    assert list(words) == [("she", 8.1), ("sells", 8.1), ("shells", 4.2)]


def test_a_typed_text_is_not_stored(client, stored):
    assert ask(client, "my secret diary").status_code == 200
    assert Practice.objects.get().sentence is None
    assert "secret" not in stored() and "diary" not in stored()


@pytest.mark.parametrize(
    ("number", "text"),
    [(1, "my secret diary"), (2, "She sells shells."), (9, "She sells shells.")],
)
def test_an_article_number_with_another_text_stores_no_words(client, shore, number, text):
    assert read(client, shore, number, text).status_code == 200
    assert Practice.objects.get().sentence is None and not PractisedWord.objects.exists()


@pytest.mark.parametrize(
    "parts",
    [
        {"article": "x", "sentence": "1"},
        {"article": "-1", "sentence": "1"},
        {"article": "1", "sentence": ""},
        {"article": "9" * 5000, "sentence": "1"},
        {"article": "1"},
        {"sentence": "1"},
    ],
)
def test_half_a_link_is_an_invalid_request(client, parts):
    assert code(ask(client, data={"text": "she"} | parts)) == (422, "invalid_request")
    assert Phone.objects.get().used == 0


@pytest.mark.parametrize(("text", "audio"), [("she blorpt", None), ("she", b"no sound")])
def test_a_refused_recording_is_not_stored(client, text, audio):
    assert ask(client, text, audio).status_code >= 400
    assert not Practice.objects.exists()


@pytest.mark.parametrize("blocked", [False, True])
def test_the_score_arrives_when_the_phone_is_deleted_meanwhile(serve, blocked):
    class Deleting(FakeScorer):
        def score(self, wav, text):
            Phone.objects.update(blocked=blocked)
            accounts.forget(Phone.objects.get())
            return super().score(wav, text)

    assert ask(serve(Deleting())).status_code == 200
    assert Phone.objects.count() == int(blocked) and not Practice.objects.exists()


def test_the_score_arrives_when_storing_fails(client, shore, monkeypatch, caplog):
    def full(*_):
        raise DatabaseError("the disk is full of She sells shells.")

    monkeypatch.setattr(PractisedWord.objects, "bulk_create", full)
    caplog.set_level(logging.DEBUG)
    assert read(client, shore).status_code == 200
    assert "DatabaseError" in caplog.text and "shells" not in caplog.text
    assert not Practice.objects.exists()


def test_deleting_the_account_deletes_the_history(client, shore):
    read(client, shore)
    client.delete("/v1/device")
    assert not Practice.objects.exists() and not PractisedWord.objects.exists()


def test_a_practice_outlives_its_sentence(client, shore):
    read(client, shore)
    texts.write(shore, ["All new."])
    assert Practice.objects.get().sentence is None
    assert PractisedWord.objects.count() == 3


def test_a_link_with_a_text_that_no_table_can_hold(client, shore):
    assert read(client, shore, 1, "she\0sells").status_code == 200
    assert Practice.objects.get().sentence is None


@pytest.mark.django_db(transaction=True)
def test_an_edit_at_the_same_moment_loses_no_score(client, shore):
    """The edit is not finished yet, so the sentence still seems to be there."""
    answers = []

    def read_and_leave():
        answers.append(read(client, shore).status_code)
        connection.close()

    reading = threading.Thread(target=read_and_leave)
    with transaction.atomic():
        texts.write(shore, ["All new."])
        reading.start()
        reading.join(1)  # it waits for the edit now
    reading.join(10)
    assert answers == [200] and Practice.objects.get().sentence is None


def test_the_admin_deletes_a_phone_without_a_list_of_its_history(admin, client, shore):
    read(client, shore)
    ticked = {"action": "delete_selected", "_selected_action": [Phone.objects.get().pk]}
    one = f"/admin/devices/phone/{Phone.objects.get().pk}/delete/"
    for page in (admin.get(one), admin.post("/admin/devices/phone/", ticked)):
        shown = page.content.decode()
        assert "whole history" in shown and "ractised" not in shown
    assert admin.post("/admin/devices/phone/", ticked | {"post": "yes"}).status_code == 302
    assert not Phone.objects.exists() and not PractisedWord.objects.exists()
