"""What the other parts may do with the text of an article."""

from collections import defaultdict

from django.db import transaction
from django.db.models import Exists, OuterRef

from voishy.articles.models import Article, Sentence


@transaction.atomic
def write(article: Article, lines: list[str]) -> None:
    """Replace the text. A sentence that stays the same keeps its row, and so its progress."""
    kept = defaultdict(list)
    for sentence in article.sentences.all():  # type: ignore[attr-defined]
        kept[sentence.text].append(sentence)
    moved, new = [], []
    for number, line in enumerate(lines, 1):
        if kept[line]:
            sentence = kept[line].pop(0)
            sentence.number = number
            moved.append(sentence)
        else:
            new.append(Sentence(article=article, number=number, text=line))
    gone = [sentence.pk for left in kept.values() for sentence in left]
    Sentence.objects.filter(pk__in=gone).delete()
    Sentence.objects.bulk_update(moved, ["number"])
    Sentence.objects.bulk_create(new)


def find(article: int, number: int, text: str) -> Sentence | None:
    """A sentence of a published article, if it still has this text."""
    return Sentence.objects.filter(
        article=article, article__published=True, number=number, text=text
    ).first()


def finished(read: set[int]) -> list[int]:
    """The published articles of which every sentence is among these."""
    unread = Sentence.objects.filter(article=OuterRef("pk")).exclude(pk__in=read)
    done = Article.objects.filter(~Exists(unread), published=True, sentences__in=read)
    return list(done.order_by("pk").distinct().values_list("pk", flat=True))
