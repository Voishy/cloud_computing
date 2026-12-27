import io

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from voishy_api.app import create_app
from voishy_api.scoring import FakeScorer


def make_audio(seconds=1.0, rate=16000, channels=1, kind="WAV"):
    file = io.BytesIO()
    sf.write(file, np.zeros((int(seconds * rate), channels)), rate, format=kind)
    return file.getvalue()


@pytest.fixture
def client():
    with TestClient(create_app(FakeScorer()), raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def send(client):
    def send(text="She sells", audio=None, **options):
        files = {"audio": ("recording.wav", make_audio() if audio is None else audio)}
        return client.post("/v1/scores", files=files, data={"text": text}, **options)

    return send
