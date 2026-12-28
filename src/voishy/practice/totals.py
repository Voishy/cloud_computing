"""Numbers without identity. They stay when the history of a phone is deleted."""

from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.db.models import Avg, Count, Max, Min, QuerySet
from django.utils import timezone

from voishy.devices import accounts
from voishy.practice.models import DailyTotal, Practice, PractisedWord, WeeklyWordTotal

FEWEST_PHONES = 5
COUNTS = {
    "phones": Count("phone", distinct=True),
    "practices": Count("pk"),
    "average": Avg("score"),
}


def begin(day: date) -> datetime:
    return datetime.combine(day, time(), timezone.get_default_timezone())


def make(today: date) -> None:
    """The totals of every day before today that has none yet, and of every week that is over."""
    last = DailyTotal.objects.aggregate(day=Max("day"))["day"]
    day = _first_day() if last is None else last + timedelta(days=1)
    while day and day < today:
        with transaction.atomic():
            _make_day(day)
            if day.weekday() == 6:
                _make_week(day - timedelta(days=6))
        day += timedelta(days=1)


def _first_day() -> date | None:
    practised = Practice.objects.aggregate(at=Min("at"))["at"]
    days = [accounts.first_day(), practised and practised.date()]
    return min((day for day in days if day), default=None)


def _between(first: date, days: int) -> QuerySet[Practice]:
    return Practice.objects.filter(at__gte=begin(first), at__lt=begin(first + timedelta(days=days)))


def _make_day(day: date) -> None:
    practices, new = _between(day, 1), accounts.new_on(day)
    DailyTotal.objects.create(day=day, new_phones=new, **practices.aggregate(**COUNTS))
    for total in practices.values("model").annotate(**COUNTS):
        DailyTotal.objects.create(day=day, **total)


def _make_week(monday: date) -> None:
    words = (
        PractisedWord.objects.filter(practice__in=_between(monday, 7))
        .values("practice__model", "word")
        .annotate(
            phones=Count("practice__phone", distinct=True),
            times=Count("pk"),
            average=Avg("score"),
        )
        .filter(phones__gte=FEWEST_PHONES)
    )
    WeeklyWordTotal.objects.bulk_create(
        WeeklyWordTotal(
            week=monday,
            model=found["practice__model"],
            word=found["word"],
            times=found["times"],
            average=found["average"],
        )
        for found in words
    )
