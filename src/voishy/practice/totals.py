"""Numbers without identity. They stay when the history of a phone is deleted."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from statistics import mean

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


class ClockIsBehind(Exception):
    """There are practices from after today."""


def begin(day: date) -> datetime:
    return datetime.combine(day, time(), timezone.get_default_timezone())


def make(today: date) -> None:
    """The totals of every day before today that has none yet, and of every week that is over."""
    if Practice.objects.filter(at__gte=begin(today + timedelta(days=1))).exists():
        raise ClockIsBehind
    # Left by a clock that was ahead. Those days are counted again when they are over.
    DailyTotal.objects.filter(day__gte=today).delete()
    WeeklyWordTotal.objects.filter(week__gte=today - timedelta(days=today.weekday())).delete()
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
    practices = _between(monday, 7)
    phones = practices.aggregate(phones=COUNTS["phones"])["phones"]
    sunday = DailyTotal.objects.filter(day=monday + timedelta(days=6), model="")
    sunday.update(week_phones=phones)
    # First for each phone: somebody who repeats a hard word 40 times is still one person.
    found = defaultdict(list)
    for model, word, times, average in (
        PractisedWord.objects.filter(practice__in=practices)
        .values_list("practice__model", "word", "practice__phone")
        .annotate(times=Count("pk"), average=Avg("score"))
        .values_list("practice__model", "word", "times", "average")
        .iterator()
    ):
        found[model, word].append((times, average))
    WeeklyWordTotal.objects.bulk_create(
        WeeklyWordTotal(
            week=monday,
            model=model,
            word=word,
            phones=len(each),
            times=sum(times for times, _ in each),
            average=mean(average for _, average in each),
        )
        for (model, word), each in found.items()
        if len(each) >= FEWEST_PHONES
    )
