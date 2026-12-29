from datetime import timedelta

import pytest
from django.apps import apps
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.db import DatabaseError
from django.utils import timezone

from voishy.devices import accounts
from voishy.devices.models import Phone
from voishy.movies.tmdb import Tmdb
from voishy.practice import totals
from voishy.practice.management.commands import daily
from voishy.practice.models import DailyTotal, Practice


def phone(number, days, **more):
    """A phone that was last used so many days ago."""
    day = timezone.now().date() - timedelta(days=days)
    return Phone.objects.create(number_hash=str(number), first_seen=day, last_seen=day, **more)


def test_a_phone_is_deleted_after_12_months_without_use(db):
    phone(1, 366)
    stays = phone(2, 364)
    call_command("daily")
    assert Phone.objects.get() == stays


def test_a_blocked_phone_keeps_only_its_block(db):
    old = phone(1, 400, blocked=True, nickname="Sari")
    Practice.objects.create(phone=old, score=5, model="m")
    for _ in range(2):
        call_command("daily")
    left = Phone.objects.get()
    assert (left.number_hash, left.blocked, left.nickname) == ("1", True, "")
    assert not Practice.objects.exists()


def test_missed_totals_come_before_the_deletion(db):
    old = phone(1, 400)
    then = timezone.now() - timedelta(days=400)
    Practice.objects.create(phone=old, at=then, score=5, model="m")
    call_command("daily")
    assert not Phone.objects.exists()
    total = DailyTotal.objects.get(day=then.date(), model="")
    assert (total.phones, total.new_phones, total.practices) == (1, 1, 1)


def broken(*_):
    raise DatabaseError("a secret")


def test_nothing_is_deleted_when_the_totals_fail(db, monkeypatch, caplog):
    phone(1, 400)
    monkeypatch.setattr(totals, "make", broken)
    with pytest.raises(SystemExit) as stopped:
        call_command("daily")
    assert stopped.value.code == 1 and Phone.objects.count() == 1
    assert "DatabaseError" in caplog.text and "secret" not in caplog.text


def test_a_part_that_fails_does_not_stop_the_others(db, monkeypatch):
    phone(1, 400)
    ended = Session.objects.create(session_key="x", expire_date=timezone.now() - timedelta(days=1))
    monkeypatch.setattr(accounts, "forget", broken)
    with pytest.raises(SystemExit):
        call_command("daily")
    assert DailyTotal.objects.exists()
    assert not Session.objects.filter(pk=ended.pk).exists()


def test_a_phone_that_comes_back_at_that_moment_stays(db):
    old = phone(1, 400)
    late = Phone.objects.get(pk=old.pk)
    Phone.objects.update(last_seen=timezone.now().date())
    accounts.forget(late, unused_since=timezone.now().date() - timedelta(days=365))
    assert Phone.objects.get() == old


@pytest.mark.parametrize("works", [True, False])
def test_docker_sees_only_a_good_run(db, monkeypatch, tmp_path, works):
    monkeypatch.setattr(daily, "DONE", tmp_path / "done")
    if works:
        call_command("daily")
    else:
        monkeypatch.setattr(totals, "make", broken)
        with pytest.raises(SystemExit):
            call_command("daily")
    assert daily.DONE.exists() == works


def test_the_movies_are_refreshed(db, monkeypatch):
    seen = []
    monkeypatch.setattr(daily, "refresh", seen.append)
    call_command("daily")
    assert seen == [apps.get_app_config("movies").tmdb] and isinstance(seen[0], Tmdb)


def test_the_next_run_is_at_one_o_clock():
    noon = timezone.now().replace(hour=12, minute=0, second=0, microsecond=0)
    assert daily.until_next(noon) == 13 * 3600
    assert daily.until_next(noon.replace(hour=0, minute=59)) == 60
    assert daily.until_next(noon.replace(hour=1)) == 24 * 3600


@pytest.mark.django_db(transaction=True)  # it closes the connection between two runs
def test_forever_goes_on_after_a_failure(monkeypatch):
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr(daily.time, "sleep", sleep)
    monkeypatch.setattr(totals, "make", broken)
    with pytest.raises(KeyboardInterrupt):
        call_command("daily", "--forever")
    assert len(waits) == 3 and all(0 < wait <= 3600 for wait in waits)
