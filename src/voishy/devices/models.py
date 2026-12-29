from django.db import models


class Phone(models.Model):
    """One account. Of its number and its key only the fingerprints are here."""

    number_hash = models.CharField(max_length=64, unique=True)
    key_hash = models.CharField(max_length=64, unique=True, null=True)
    nickname = models.CharField(max_length=30, blank=True)
    blocked = models.BooleanField(
        default=False, help_text="Deleting a phone here also ends its block."
    )
    daily_limit = models.PositiveIntegerField(
        "scores a day", null=True, blank=True, help_text="Empty means the usual limit."
    )
    used_on = models.DateField(null=True)
    used = models.PositiveIntegerField("scores on that day", default=0)
    first_seen = models.DateField(null=True)
    last_seen = models.DateField(null=True, db_index=True)

    def __str__(self) -> str:
        return f"Phone {self.pk}"  # the admin's log keeps this after the account is gone

    @property
    def is_authenticated(self) -> bool:
        """The framework asks this of whoever sent the request."""
        return True
