"""The words of a text, and where they are."""

import re
from dataclasses import dataclass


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
