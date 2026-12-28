from django.db import models


class Article(models.Model):
    title = models.CharField(max_length=200)
    level = models.CharField(
        max_length=2, choices=[(name, name) for name in ("A1", "A2", "B1", "B2", "C1")]
    )
    author = models.CharField(max_length=200, blank=True)
    source = models.CharField(max_length=500, blank=True)
    published = models.BooleanField(default=False, help_text="Visible in the app.")
    changed = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.title


class Sentence(models.Model):
    article = models.ForeignKey(Article, models.CASCADE, related_name="sentences")
    number = models.PositiveIntegerField()  # from 1
    text = models.CharField(max_length=500)

    class Meta:
        ordering = ("number",)
        constraints = (
            # Checked at the end, because sentences change places.
            models.UniqueConstraint(
                fields=("article", "number"),
                name="one_sentence_per_number",
                deferrable=models.Deferrable.DEFERRED,
            ),
        )

    def __str__(self) -> str:
        return self.text
