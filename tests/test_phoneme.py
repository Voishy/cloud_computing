from pathlib import Path

import pytest
from voishy_scoring.methods.base import REFUSED
from voishy_scoring.methods.base import Scores as ModelScores
from voishy_scoring.phoneme.lexicon import Lexicon, split_words

from voishy.scorer.base import Rating, Unclear, UnknownWords
from voishy.scorer.phoneme import PhonemeScorer
from voishy.words import find_words

WAV = Path("recording.wav")


class Method:
    lexicon = Lexicon()

    def __init__(self, answer=None):
        self.answer = answer

    def score(self, wav, text):
        self.lexicon.sounds(text)
        return self.answer


def test_sounds_get_their_names_without_stress():
    scorer = PhonemeScorer(Method(ModelScores(7.0, [5.0, 9.0], [[4.0, 6.0], [8.0, 9.0]])))
    assert scorer.score(WAV, "The sea") == Rating(
        7.0, [5.0, 9.0], [[("DH", 4.0), ("AH", 6.0)], [("S", 8.0), ("IY", 9.0)]]
    )


def test_a_refused_recording_is_unclear():
    with pytest.raises(Unclear):
        PhonemeScorer(Method(REFUSED)).score(WAV, "sea")


def test_unknown_words_are_passed_on():
    with pytest.raises(UnknownWords) as error:
        PhonemeScorer(Method()).score(WAV, "the blorpt 42")
    assert error.value.words == ["blorpt", "42"]


@pytest.mark.parametrize("text", ["Let’s re-do SEA!", "'tis o'clock_two", "rock 'n' roll—now", "É"])
def test_the_server_and_the_model_see_the_same_words(text):
    assert [word.text for word in find_words(text)] == split_words(text)


def test_unknown_words_are_found_without_a_recording():
    scorer = PhonemeScorer(Method())
    assert scorer.unknown_words("The sea.\nShe sells.") == []
    assert scorer.unknown_words("The blorpt.\n42 blorpt") == ["blorpt", "42"]
