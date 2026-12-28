"""How the app is used, for the admin."""

from datetime import timedelta
from typing import Any

from django.db.models import Avg, Count, F, FloatField, Sum
from django.db.models.functions import TruncWeek
from django.utils import timezone

from voishy.practice.forecast import line
from voishy.practice.models import Practice, WeeklyWordTotal
from voishy.practice.report import NEEDS_PRACTICE_BELOW, WEEKS, monday
from voishy.practice.totals import begin

WORDS = 20


def overview() -> dict[str, Any]:
    """The last 12 weeks that are over, the next 4, and words that are low for nearly everyone."""
    this_week = monday(timezone.now().date())
    first = this_week - timedelta(weeks=WEEKS)
    counted = {
        week.date(): {"phones": phones, "practices": practices, "score": score}
        for week, phones, practices, score in Practice.objects.filter(
            at__gte=begin(first), at__lt=begin(this_week)
        )
        .annotate(week=TruncWeek("at"))
        .values_list("week")
        .annotate(Count("phone", distinct=True), Count("pk"), Avg("score"))
    }
    nothing = {"phones": 0, "practices": 0, "score": None}
    starts = [first + timedelta(weeks=i) for i in range(WEEKS)]
    weeks: list[dict[str, Any]] = [
        {"start": start} | counted.get(start, nothing) for start in starts
    ]
    # The weeks before the first practice say nothing about growth.
    used = weeks[next((i for i, week in enumerate(weeks) if week["practices"]), WEEKS) :]
    phones, practices = (line([week[name] for week in used]) for name in ("phones", "practices"))
    ahead = zip(phones or [], practices or [], strict=True)
    return {
        "weeks": weeks,
        "forecast": [
            {"start": this_week + timedelta(weeks=i), "phones": phones, "practices": practices}
            for i, (phones, practices) in enumerate(ahead)
        ],
        "words": WeeklyWordTotal.objects.filter(week__gte=first)
        .values("word")
        .annotate(
            count=Sum("times"),
            score=Sum(F("times") * F("average"), output_field=FloatField()) / Sum("times"),
        )
        .filter(score__lt=NEEDS_PRACTICE_BELOW)
        .order_by("score", "word")[:WORDS],
    }
