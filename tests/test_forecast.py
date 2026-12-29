import pytest

from voishy.practice.forecast import line


@pytest.mark.parametrize(
    ("weeks", "expected"),
    [
        ([10, 20, 30, 40], [50, 60, 70, 80]),
        ([40, 30, 20, 10], [0, 0, 0, 0]),
        ([7, 7, 7, 7, 7], [7, 7, 7, 7]),
        ([1000, 1000, 1, 1, 1, 1, 1, 1, 1, 1], [1, 1, 1, 1]),  # only the last 8 count
        ([10, 20, 30], None),
        ([], None),
    ],
)
def test_forecast(weeks, expected):
    assert line(weeks) == expected
