"""How the app is used, for the admin."""

from datetime import timedelta
from typing import Any

from django.db.models import F, FloatField, Max, Sum
from django.db.models.functions import NullIf, TruncWeek
from django.utils import timezone

from voishy.practice.forecast import line
from voishy.practice.models import DailyTotal, WeeklyWordTotal
from voishy.practice.report import NEEDS_PRACTICE_BELOW, WEEKS

WORDS = 20


def overview() -> dict[str, Any]:
    """The last 12 weeks that were counted, the next 4, and words that are low for nearly everyone.

    All from the totals, so that the past stays the same when a phone is deleted."""
    days = DailyTotal.objects.filter(model="")
    sunday = days.filter(week_phones__isnull=False).aggregate(day=Max("day"))["day"]
    next_week = (sunday or timezone.now().date()) + timedelta(days=1)
    first = next_week - timedelta(weeks=WEEKS)
    counted = {
        week: {"phones": phones, "practices": practices, "score": score}
        for week, phones, practices, score in days.filter(day__gte=first, day__lt=next_week)
        .annotate(week=TruncWeek("day"))
        .values_list("week")
        .annotate(
            Sum("week_phones"),
            Sum("practices"),
            score=Sum(F("practices") * F("average"), output_field=FloatField())
            / NullIf(Sum("practices"), 0),
        )
    }
    nothing = {"phones": 0, "practices": 0, "score": None}
    starts = [first + timedelta(weeks=i) for i in range(WEEKS)] if sunday else []
    weeks: list[dict[str, Any]] = [
        {"start": start} | counted.get(start, nothing) for start in starts
    ]
    # The weeks before the first practice say nothing about growth.
    used = weeks[next((i for i, week in enumerate(weeks) if week["practices"]), len(weeks)) :]
    phones, practices = (line([week[name] for week in used]) for name in ("phones", "practices"))
    ahead = zip(phones or [], practices or [], strict=True)
    return {
        "weeks": weeks,
        "forecast": [
            {"start": next_week + timedelta(weeks=i), "phones": phones, "practices": practices}
            for i, (phones, practices) in enumerate(ahead)
        ],
        "words": WeeklyWordTotal.objects.filter(week__gte=first)
        .values("word")
        .annotate(
            count=Sum("times"),
            score=Sum(F("phones") * F("average"), output_field=FloatField()) / Sum("phones"),
        )
        .filter(score__lt=NEEDS_PRACTICE_BELOW)
        .order_by("score", "word")[:WORDS],
    }
