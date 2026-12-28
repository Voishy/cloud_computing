"""What the next weeks may bring."""

from statistics import linear_regression


def line(weeks: list[int]) -> list[int] | None:
    """The next 4 weeks on a straight line through the last 8. Below 4 weeks: `None`."""
    last = weeks[-8:]
    if len(last) < 4:
        return None
    slope, start = linear_regression(range(len(last)), last)
    return [max(0, round(start + slope * (len(last) + ahead))) for ahead in range(4)]
