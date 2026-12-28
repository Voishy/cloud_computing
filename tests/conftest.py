import io

import httpx2
import numpy as np
import pytest
import soundfile as sf
from django.core.signals import request_finished, request_started
from django.core.wsgi import get_wsgi_application
from django.db import close_old_connections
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


@pytest.fixture
def web():
    """Calls Django inside this process, the way the app does."""
    django = httpx2.WSGITransport(app=get_wsgi_application(), raise_app_exceptions=False)
    # Django's own test client does this too: closing would end the transaction of the test.
    for signal in (request_started, request_finished):
        signal.disconnect(close_old_connections)
    with httpx2.Client(transport=django, base_url="http://localhost") as web:
        yield web
    for signal in (request_started, request_finished):
        signal.connect(close_old_connections)
