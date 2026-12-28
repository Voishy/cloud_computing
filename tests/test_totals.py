from datetime import UTC, date, datetime, timedelta

import pytest
from django.utils import timezone

from voishy.devices import accounts
from voishy.devices.models import Phone
from voishy.practice import totals
from voishy.practice.models import DailyTotal, Practice, PractisedWord, WeeklyWordTotal

MONDAY = date(2026, 12, 21)
OVERVIEW = "/admin/overview/"


def phone(number, first_seen=MONDAY):
    return Phone.objects.create(number_hash=str(number), first_seen=first_seen, last_seen=MONDAY)


def practise(phone, day=MONDAY, score=8.0, model="m1", words=(), hour=12):
    at = datetime(day.year, day.month, day.day, hour, tzinfo=UTC)
    practice = Practice.objects.create(phone=phone, at=at, score=score, model=model)
    for word, points in words:
        PractisedWord.objects.create(practice=practice, word=word, score=points)


def row(day, model=""):
    total = DailyTotal.objects.get(day=day, model=model)
    return total.phones, total.new_phones, total.practices, total.average


def test_totals_of_a_day(db):
    old, new = phone(1, MONDAY - timedelta(days=1)), phone(2)
    practise(old, score=4.0, hour=0)
    practise(old, score=8.0, hour=23)
    practise(new, score=9.0, model="m2")
    totals.make(MONDAY + timedelta(days=1))
    assert row(MONDAY) == (2, 1, 3, 7.0)
    assert row(MONDAY, "m1") == (1, None, 2, 6.0)
    assert row(MONDAY, "m2") == (1, None, 1, 9.0)
    assert row(MONDAY - timedelta(days=1)) == (0, 1, 0, None)


def test_today_is_not_counted_yet(db):
    practise(phone(1))
    totals.make(MONDAY)
    assert not DailyTotal.objects.exists()


def test_nothing_at_all(db):
    totals.make(MONDAY)
    assert not DailyTotal.objects.exists()


def test_missed_days_are_made_later_and_only_once(db):
    someone = phone(1)
    practise(someone)
    totals.make(MONDAY + timedelta(days=1))
    practise(someone, MONDAY + timedelta(days=3))
    for _ in range(2):
        totals.make(MONDAY + timedelta(days=5))
    days = DailyTotal.objects.filter(model="").order_by("day").values_list("day", "practices")
    assert [count for _, count in days] == [1, 0, 0, 1, 0]


def test_a_word_of_four_phones_leaves_no_trace(db):
    for number in range(5):
        words = [("sea", number)] if number == 4 else [("sea", number), ("rare", 1.0)]
        practise(phone(number), MONDAY + timedelta(days=number), words=words)
    practise(Phone.objects.first(), words=[("rare", 1.0)])  # often, but still four phones
    totals.make(MONDAY + timedelta(days=6))
    assert not WeeklyWordTotal.objects.exists()  # the week is not over
    totals.make(MONDAY + timedelta(days=7))
    word = WeeklyWordTotal.objects.get()
    assert (word.week, word.model, word.word) == (MONDAY, "m1", "sea")
    assert (word.times, word.average) == (5, 2.0)


def test_totals_stay_when_a_phone_is_deleted(db):
    someone = phone(1)
    practise(someone)
    totals.make(MONDAY + timedelta(days=1))
    accounts.forget(someone)
    totals.make(MONDAY + timedelta(days=2))
    assert row(MONDAY) == (1, 1, 1, 8.0)


@pytest.fixture
def after_new_year(monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: datetime(2027, 1, 6, tzinfo=UTC))


def test_the_overview_with_no_data_at_all(admin):
    page = admin.get(OVERVIEW)
    assert page.status_code == 200 and "4 weeks" in page.content.decode()
    assert OVERVIEW in admin.get("/admin/").content.decode()


def test_the_overview(admin, after_new_year):
    someone, other = phone(1), phone(2)
    for i, count in enumerate((40, 30, 20, 10)):  # the newest first
        for _ in range(count):
            practise(someone, MONDAY + timedelta(weeks=1 - i))
    practise(other, MONDAY + timedelta(weeks=2))  # this week is not over
    WeeklyWordTotal.objects.create(week=MONDAY, model="m1", word="sixth", times=1, average=2.0)
    WeeklyWordTotal.objects.create(
        week=MONDAY - timedelta(weeks=1), model="m1", word="sixth", times=3, average=6.0
    )
    WeeklyWordTotal.objects.create(week=MONDAY, model="m1", word="easy", times=9, average=8.0)
    shown = admin.get(OVERVIEW).context
    assert len(shown["weeks"]) == 12
    assert [week["practices"] for week in shown["weeks"]] == [0] * 8 + [10, 20, 30, 40]
    assert shown["weeks"][-1] == {
        "start": MONDAY + timedelta(weeks=1),
        "phones": 1,
        "practices": 40,
        "score": 8.0,
    }
    assert [(week["phones"], week["practices"]) for week in shown["forecast"]] == [
        (1, 50),
        (1, 60),
        (1, 70),
        (1, 80),
    ]
    assert shown["forecast"][0]["start"] == MONDAY + timedelta(weeks=2)
    assert [(w["word"], w["score"], w["count"]) for w in shown["words"]] == [("sixth", 5.0, 4)]


def test_the_overview_says_what_it_is(admin):
    page = admin.get(OVERVIEW).content.decode()
    assert "beta" in page and "a hint, not a proof" in page


def test_the_overview_is_only_for_the_admin(web):
    assert web.get(OVERVIEW).status_code == 302


def test_totals_can_be_read_but_not_changed(admin, db):
    DailyTotal.objects.create(day=MONDAY, phones=1, practices=1, average=7.0)
    assert "Dec. 21, 2026" in admin.get("/admin/practice/dailytotal/").content.decode()
    assert admin.get("/admin/practice/dailytotal/add/").status_code == 403
    assert admin.get("/admin/practice/weeklywordtotal/").status_code == 200
