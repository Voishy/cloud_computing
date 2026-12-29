"""What stays of a scored recording."""

import logging

from django.db import Error, transaction

from voishy.articles import texts
from voishy.devices import accounts
from voishy.devices.models import Phone
from voishy.practice.models import Practice, PractisedWord
from voishy.scorer.base import Rating
from voishy.words import Word

log = logging.getLogger("voishy")


def remember(
    phone: Phone,
    rating: Rating,
    model: str,
    text: str,
    words: list[Word],
    place: tuple[int, int] | None,
) -> None:
    """Store the score, and the words if the text is really the one at this place of an article.

    Never raises: the user gets the score even when it cannot be stored.
    """
    try:
        with transaction.atomic():
            if not accounts.hold(phone):  # deleted while the model was working
                return
            sentence = texts.find(*place, text) if place else None
            practice = Practice.objects.create(
                phone=phone, score=rating.total, model=model, sentence=sentence
            )
            if sentence:
                PractisedWord.objects.bulk_create(
                    PractisedWord(practice=practice, word=word.text, score=score)
                    for word, score in zip(words, rating.words, strict=True)
                )
    except Error as error:
        log.error("score not stored: %s", type(error).__name__)
