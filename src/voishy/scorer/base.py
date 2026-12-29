"""What the server needs from a scoring model, and a fake one for tests and app work."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from voishy.words import find_words


@dataclass(frozen=True)
class Rating:
    """Scores from 0 to 10: the recording, each word, and each sound of each word."""

    total: float
    words: list[float]
    sounds: list[list[tuple[str, float]]]


class Unclear(Exception):
    """The recording does not hold the text: silence, noise or something else."""


class UnknownWords(Exception):
    def __init__(self, words: list[str]):
        super().__init__("the text has words without a known pronunciation")
        self.words = words


class Scorer(Protocol):
    model: str

    def load(self) -> None:
        """Slow work before the first recording."""
        ...

    def score(self, wav: Path, text: str) -> Rating:
        """Raises `Unclear` or `UnknownWords`. Never called twice at the same time."""
        ...

    def unknown_words(self, text: str) -> list[str]:
        """Only looks in the dictionary: works before `load`, and while something is scored."""
        ...


class FakeScorer:
    """The same answer for every recording. "blorpt" and "unclear" give the two refusals."""

    model = "fake"

    def load(self) -> None:
        pass

    def score(self, wav: Path, text: str) -> Rating:
        words = [word.text for word in find_words(text)]
        if unknown := self.unknown_words(text):
            raise UnknownWords(unknown)
        if "unclear" in words:
            raise Unclear
        # Every third word needs practice, so the app can show both kinds.
        scores = [4.2 if i % 3 == 2 else 8.1 for i in range(len(words))]
        return Rating(7.9, scores, [[("S", score), ("IY", score)] for score in scores])

    def unknown_words(self, text: str) -> list[str]:
        return ["blorpt"] if "blorpt" in [word.text for word in find_words(text)] else []
