"""The words of a text, and where they are."""

import re
from dataclasses import dataclass

from django.conf import settings

from voishy.problems import Problem


@dataclass(frozen=True)
class Word:
    """`start` and `end` count UTF-16 units, as Kotlin, Java and JavaScript do."""

    text: str
    start: int
    end: int


def _units(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def find_words(text: str) -> list[Word]:
    """Each word and its place in `text`. An apostrophe stays in a word, a hyphen splits it."""
    plain = text.replace("’", "'")
    return [
        Word(
            found.group().lower(),
            _units(text[: found.start()]),
            _units(text[: found.end()]),
        )
        for found in re.finditer(r"[^\W_]+(?:'[^\W_]+)*", plain)
    ]


def check_text(text: str) -> list[Word]:
    """The words of one sentence, or a `Problem` if the scorer would not take it."""
    words, most = find_words(text), settings.VOISHY["max_words"]
    longest = settings.VOISHY["max_characters"]
    if not words:
        raise Problem("text_empty", "Send the sentence that was read.")
    if len(words) > most or len(text) > longest:
        raise Problem("text_too_long", f"Send at most {most} words and {longest} characters.")
    return words
