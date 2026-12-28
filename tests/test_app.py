import io
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from conftest import make_audio
from fastapi.testclient import TestClient

from voishy.scorer.base import FakeScorer, Rating
from voishy.words import find_words
from voishy_api.app import create_app


def test_positions_point_at_the_word():
    text = "Let’s re-do SEA!"
    words = find_words(text)
    assert [w.text for w in words] == ["let's", "re", "do", "sea"]
    assert [text[w.start : w.end] for w in words] == ["Let’s", "re", "do", "SEA"]


def test_openapi_file_is_current():
    saved = json.loads((Path(__file__).parents[1] / "openapi.json").read_text())
    assert saved == create_app(FakeScorer()).openapi(), "run: python -m voishy_api.openapi"


class Scores(FakeScorer):
    def __init__(self, answer):
        self.answer = answer

    def score(self, wav, text):
        self.wav = wav
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def ask(scorer, text="sea"):
    with TestClient(create_app(scorer), raise_server_exceptions=False) as client:
        return client.post("/v1/scores", files={"audio": make_audio()}, data={"text": text})


def test_a_word_just_below_six_still_needs_practice():
    word = ask(Scores(Rating(7.94, [5.96], [[("S", 5.0)]]))).json()["words"][0]
    assert word["score"] == 6.0 and word["needs_practice"] is True


@pytest.mark.parametrize("answer", [Rating(5, [5], [[("S", 5)]]), RuntimeError("secret text")])
def test_the_recording_is_deleted_after_every_answer(answer):
    scorer = Scores(answer)
    ask(scorer)
    assert not scorer.wav.exists()


def test_an_error_in_the_model_tells_nothing(caplog):
    answer = ask(Scores(RuntimeError("secret text")))
    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")
    assert "secret" not in answer.text and "secret" not in caplog.text
    assert "RuntimeError" in caplog.text


@pytest.mark.parametrize(("path", "status"), [("/nothing", 404), ("/v1/scores", 405)])
def test_other_paths_answer_in_the_same_shape(client, path, status):
    answer = client.get(path)
    assert (answer.status_code, answer.json()["code"]) == (status, "invalid_request")


def test_a_large_upload_without_a_size_is_stopped_too(client):
    def pieces():
        yield b'--x\r\nContent-Disposition: form-data; name="audio"; filename="a.wav"\r\n\r\n'
        for _ in range(40):
            yield b"0" * 100_000

    kind = {"content-type": "multipart/form-data; boundary=x"}
    answer = client.post("/v1/scores", content=pieces(), headers=kind)
    assert (answer.status_code, answer.json()["code"]) == (413, "upload_too_large")


def test_positions_count_like_kotlin_does():
    text = "😀 she"
    word = find_words(text)[0]
    as_kotlin = text.encode("utf-16-le")
    assert as_kotlin[2 * word.start : 2 * word.end].decode("utf-16-le") == "she"


def test_any_unexpected_error_has_the_usual_shape(caplog):
    one_word_too_many = Rating(5, [5, 5], [[("S", 5)], [("S", 5)]])
    answer = ask(Scores(one_word_too_many))
    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")
    assert "ValueError" in caplog.text


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_a_recording_with_impossible_numbers_is_not_usable(send, bad):
    file = io.BytesIO()
    sf.write(file, np.array([0.0, bad, 0.0] * 1000), 16000, format="WAV", subtype="FLOAT")
    answer = send(audio=file.getvalue())
    assert (answer.status_code, answer.json()["code"]) == (415, "not_wav")


@pytest.mark.parametrize("text", ["", " "])
def test_no_text_at_all_is_empty_like_only_spaces(send, text):
    answer = send(text)
    assert (answer.status_code, answer.json()["code"]) == (422, "text_empty")
