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
