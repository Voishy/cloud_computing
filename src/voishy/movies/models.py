from django.core.validators import URLValidator
from django.db import models


class Movie(models.Model):
    title = models.CharField(max_length=300)
    overview = models.TextField(blank=True)
    poster = models.CharField(
        max_length=500,
        blank=True,
        validators=[URLValidator(schemes=["https"])],
        help_text="The https address of a picture that you may use.",
    )
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    tmdb_id = models.PositiveBigIntegerField("TMDB number", unique=True, null=True, editable=False)
    published = models.BooleanField(default=False, help_text="Visible in the app.")
    refreshed = models.DateTimeField("last seen at TMDB", null=True, editable=False)

    def __str__(self) -> str:
        return self.title

    @property
    def source(self) -> str:
        return "own" if self.tmdb_id is None else "tmdb"
