"""What the Android app may rely on. Nabiel approves changes to this file."""

import pytest
from conftest import make_audio


def test_a_good_recording_gets_scores(send):
    answer = send("She sells")
    assert answer.status_code == 200
    body = answer.json()
    assert set(body) == {"score", "words", "model"}
    assert 0 <= body["score"] <= 10 and body["model"]
    first, second = body["words"]
    assert set(first) == {"text", "start", "end", "score", "needs_practice", "sounds"}
    assert (first["text"], first["start"], first["end"]) == ("she", 0, 3)
    assert (second["text"], second["start"], second["end"]) == ("sells", 4, 9)
    assert set(first["sounds"][0]) == {"sound", "score"}
    for word in body["words"]:
        assert 0 <= word["score"] <= 10
        assert word["needs_practice"] is (word["score"] < 6)


@pytest.mark.parametrize(
    ("status", "code", "text", "audio"),
    [
        (413, "upload_too_large", "she", b"0" * 3_100_000),
        (415, "not_wav", "she", b"this is not audio"),
        (415, "not_wav", "she", b""),
        (415, "not_wav", "she", make_audio(kind="FLAC")),
        (415, "not_wav", "she", make_audio(seconds=0.001, rate=1_000_003)),
        (422, "recording_too_long", "she", make_audio(seconds=15.1)),
        (422, "text_too_long", "she " * 31, make_audio()),
        (422, "text_too_long", "a" * 1000, make_audio()),
        (422, "text_empty", " ... ", make_audio()),
        (422, "unknown_words", "she blorpt", make_audio()),
        (422, "recording_unclear", "this is unclear", make_audio()),
    ],
)
def test_every_problem_has_its_own_code(send, status, code, text, audio):
    answer = send(text, audio)
    body = answer.json()
    assert (answer.status_code, body["status"], body["code"]) == (status, status, code)
    assert answer.headers["content-type"] == "application/problem+json"
    assert body["title"] and body["detail"]


def test_unknown_words_are_listed(send):
    assert send("she blorpt").json()["words"] == ["blorpt"]


def test_the_longest_allowed_recording_and_text_are_accepted(send):
    assert send("she " * 30, make_audio(seconds=15)).status_code == 200


@pytest.mark.parametrize("request_parts", [{}, {"data": {"text": "she"}}])
def test_a_missing_part_is_an_invalid_request(client, request_parts):
    answer = client.post("/v1/scores", **request_parts)
    assert (answer.status_code, answer.json()["code"]) == (422, "invalid_request")


def test_health_names_the_model(client):
    answer = client.get("/health")
    assert answer.status_code == 200
    assert answer.json()["status"] == "ok" and answer.json()["model"]
