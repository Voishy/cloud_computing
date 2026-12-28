import io

import httpx2
import numpy as np
import pytest
import soundfile as sf
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.cache import caches
from django.core.wsgi import get_wsgi_application
from django.db import connection
from django.db.backends.base.base import BaseDatabaseWrapper
from django.test import Client

from voishy.articles import texts
from voishy.articles.models import Article
from voishy.devices import accounts
from voishy.practice.limits import Limiter
from voishy.practice.remote import RemoteScorer
from voishy.scorer.base import FakeScorer
from voishy.scorer.desk import Desk


def make_audio(seconds=1.0, rate=16000, channels=1, kind="WAV"):
    file = io.BytesIO()
    sf.write(file, np.zeros((int(seconds * rate), channels)), rate, format=kind)
    return file.getvalue()


@pytest.fixture
def send(client):
    def send(text="She sells", audio=None, **options):
        files = {"audio": ("recording.wav", make_audio() if audio is None else audio)}
        return client.post("/v1/scores", files=files, data={"text": text}, **options)

    return send


@pytest.fixture(autouse=True)
def nobody_was_here_before():
    for cache in caches.all(initialized_only=True):
        cache.clear()


@pytest.fixture
def connect(db, monkeypatch):
    """Calls Django inside this process, the way the app does."""
    # Django closes old connections around a request, which would end the transaction of the test.
    monkeypatch.setattr(BaseDatabaseWrapper, "close_if_unusable_or_obsolete", lambda self: None)
    django = httpx2.WSGITransport(app=get_wsgi_application(), raise_app_exceptions=False)
    return lambda **headers: httpx2.Client(
        transport=django, base_url="http://localhost", headers=headers
    )


@pytest.fixture
def web(connect):
    """Somebody without a key."""
    return connect()


@pytest.fixture
def register(connect):
    """A phone with an account."""
    return lambda number: connect(authorization=f"Bearer {accounts.register(number)[1]}")


@pytest.fixture
def serve(register, settings, monkeypatch):
    """Runs both services with this scorer and these limits, for one phone."""
    settings.ROOT_URLCONF = "both_urls"
    inside = httpx2.WSGITransport(app=get_wsgi_application(), raise_app_exceptions=False)
    practice, scorer = apps.get_app_config("practice"), apps.get_app_config("scorer")

    def serve(model=None, waiting=2, per_minute=10, per_day=300, total_per_day=500):
        desk = Desk(model or FakeScorer(), waiting)
        desk.start()
        monkeypatch.setattr(scorer, "desk", desk, raising=False)
        monkeypatch.setattr(practice, "limiter", Limiter(per_minute, per_day, total_per_day))
        monkeypatch.setattr(practice, "scorer", RemoteScorer("http://scorer", inside))
        return register("the-usual-phone")

    return serve


@pytest.fixture
def client(serve):
    return serve()


@pytest.fixture
def admin(db):
    """A browser that is signed in to the dashboard."""
    get_user_model().objects.create_superuser(email="admin@example.com", password="x")
    browser = Client()
    browser.post("/admin/login/", {"username": "admin@example.com", "password": "x"})
    return browser


@pytest.fixture
def stored(db):
    """Every row of every table, as text."""

    def stored():
        with connection.cursor() as cursor:
            rows = []
            for table in connection.introspection.table_names():
                cursor.execute(f'SELECT t::text FROM "{table}" t')
                rows += [row for (row,) in cursor.fetchall()]
        return "\n".join(rows)

    return stored


@pytest.fixture
def shore(db):
    """A published article."""
    article = Article.objects.create(title="The shore", level="A2", published=True)
    texts.write(article, ["She sells shells.", "By the sea."])
    return article
