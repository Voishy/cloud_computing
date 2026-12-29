from django.db import models
from django.utils import timezone


class Practice(models.Model):
    """One scored recording. The recording is not here, and neither is a text that was typed."""

    phone = models.ForeignKey("devices.Phone", models.CASCADE)
    at = models.DateTimeField(default=timezone.now, db_index=True)
    score = models.FloatField()
    model = models.CharField(max_length=50)
    sentence = models.ForeignKey("articles.Sentence", models.SET_NULL, null=True)


class PractisedWord(models.Model):
    """A word of an article. Words of a typed text can be private, so they are not here."""

    practice = models.ForeignKey(Practice, models.CASCADE)
    word = models.CharField(max_length=500)
    score = models.FloatField()


class DailyTotal(models.Model):
    """One day of everybody together. It stays when the phones are gone."""

    day = models.DateField()
    model = models.CharField(max_length=50, blank=True)  # empty: all models together
    phones = models.PositiveIntegerField()
    new_phones = models.PositiveIntegerField(null=True)  # only for all models together
    practices = models.PositiveIntegerField()
    # Only on a Sunday, for all models together: the phones of the whole week.
    week_phones = models.PositiveIntegerField(null=True, editable=False)
    average = models.FloatField("average score", null=True)

    class Meta:
        constraints = (models.UniqueConstraint(fields=("day", "model"), name="one_total_per_day"),)

    def __str__(self) -> str:
        return f"{self.day} {self.model}".strip()


class WeeklyWordTotal(models.Model):
    """Only words that at least 5 phones practised, so that nobody can be recognised."""

    week = models.DateField()  # its Monday
    model = models.CharField(max_length=50)
    word = models.CharField(max_length=500)
    phones = models.PositiveIntegerField()
    times = models.PositiveIntegerField()
    average = models.FloatField("average score")  # every phone counts once

    class Meta:
        constraints = (
            models.UniqueConstraint(fields=("week", "model", "word"), name="one_total_per_word"),
        )

    def __str__(self) -> str:
        return f"{self.word}, week of {self.week}"
