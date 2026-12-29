"""The real scorer: the phoneme method of the machine learning repo."""

from pathlib import Path
from typing import Protocol

from voishy_scoring.methods.base import Scores
from voishy_scoring.methods.phoneme import Phoneme
from voishy_scoring.phoneme.lexicon import Lexicon, UnknownWord

from voishy.scorer.base import Rating, Unclear, UnknownWords


class Method(Protocol):
    lexicon: Lexicon

    def score(self, wav: Path, text: str) -> Scores: ...


class PhonemeScorer:
    """Score one recording at a time: the model swaps its own weights while it runs."""

    model = "v0.1.0-beta"

    def __init__(self, method: Method | None = None):
        self._method = method or Phoneme(device="cpu")

    def load(self) -> None:
        if isinstance(self._method, Phoneme):
            _ = self._method.models

    def unknown_words(self, text: str) -> list[str]:
        try:
            self._method.lexicon.sounds(text)
        except UnknownWord as error:
            return list(dict.fromkeys(error.words))
        return []

    def score(self, wav: Path, text: str) -> Rating:
        try:
            names = self._method.lexicon.sounds(text)
            got = self._method.score(wav, text)
        except UnknownWord as error:
            raise UnknownWords(error.words) from None
        if got.total is None or got.words is None or got.phones is None:
            raise Unclear
        return Rating(
            total=got.total,
            words=got.words,
            sounds=[
                [(name.rstrip("012"), score) for name, score in zip(word, scores, strict=True)]
                for word, scores in zip(names, got.phones, strict=True)
            ],
        )
