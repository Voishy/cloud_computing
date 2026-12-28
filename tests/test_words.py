from voishy.words import find_words


def test_positions_point_at_the_word():
    text = "Let’s re-do SEA!"
    words = find_words(text)
    assert [w.text for w in words] == ["let's", "re", "do", "sea"]
    assert [text[w.start : w.end] for w in words] == ["Let’s", "re", "do", "SEA"]


def test_positions_count_like_kotlin_does():
    text = "😀 she"
    word = find_words(text)[0]
    as_kotlin = text.encode("utf-16-le")
    assert as_kotlin[2 * word.start : 2 * word.end].decode("utf-16-le") == "she"
