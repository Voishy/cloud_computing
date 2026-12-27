from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_no_key_file_is_in_the_repo():
    assert not list(ROOT.glob("**/serviceAccountKey*.json"))
