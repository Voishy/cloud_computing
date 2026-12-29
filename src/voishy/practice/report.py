"""How one phone is doing."""

from datetime import date, datetime, time, timedelta
from typing import Any

from django.db.models import Avg, Count
from django.db.models.functions import TruncWeek
from django.utils import timezone

from voishy.articles import texts
from voishy.devices.models import Phone
from voishy.practice.models import Practice, PractisedWord

WEEKS, WORDS = 12, 10
NEEDS_PRACTICE_BELOW = 6


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def report(phone: Phone) -> dict[str, Any]:
    mine = Practice.objects.filter(phone=phone)
    first = monday(timezone.now().date()) - timedelta(weeks=WEEKS - 1)
    since = datetime.combine(first, time(), timezone.get_default_timezone())
    weeks = {
        week.date(): (count, score)
        for week, count, score in mine.filter(at__gte=since)
        .annotate(week=TruncWeek("at"))
        .values_list("week")
        .annotate(Count("pk"), Avg("score"))
    }
    starts = [first + timedelta(weeks=i) for i in range(WEEKS)]
    words = (
        PractisedWord.objects.filter(practice__phone=phone, practice__at__gte=since)
        .values("word")
        .annotate(average=Avg("score"), times=Count("pk"))
        .filter(average__lt=NEEDS_PRACTICE_BELOW)
        .order_by("average", "word")[:WORDS]
    )
    read = mine.filter(sentence__isnull=False).values_list("sentence", flat=True).distinct()
    return {
        "beta": True,
        "practices": mine.count(),
        "finished_articles": texts.finished(set(read)),
        "weeks": [
            {"start": start, "practices": count, "score": _rounded(score)}
            for start in starts
            for count, score in [weeks.get(start, (0, None))]
        ],
        "words": [
            {"word": w["word"], "score": _rounded(w["average"]), "times": w["times"]} for w in words
        ],
    }


def _rounded(score: float | None) -> float | None:
    return None if score is None else round(score, 1)
