import pytest
from django.db import OperationalError, connection


@pytest.mark.django_db
def test_live_when_the_database_answers(web):
    answer = web.get("/live")
    assert (answer.status_code, answer.json()) == (200, {"status": "ok"})


def test_not_live_without_the_database(web, monkeypatch):
    def off(*_):
        raise OperationalError("the database at 10.0.0.1 is off")

    with monkeypatch.context() as broken:
        broken.setattr(connection, "cursor", off)
        answer = web.get("/live")
    assert (answer.status_code, answer.json()["code"]) == (503, "server_busy")
    assert "10.0.0.1" not in answer.text


def test_the_logs_are_in_utc(settings):
    """Django's own choice is Chicago, and it also sets the clock of the logs."""
    assert settings.TIME_ZONE == "UTC"
