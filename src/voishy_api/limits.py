"""Protect a small server: one scoring at a time, and a limit for each address."""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from ipaddress import IPv6Address, ip_address
from math import ceil

MINUTE, DAY = 60, 86_400


class Busy(Exception):
    """Every place in the queue is taken."""


class Turnstile:
    def __init__(self, waiting: int):
        self._places = threading.BoundedSemaphore(1 + waiting)
        self._turn = threading.Lock()

    @contextmanager
    def place(self) -> Iterator[None]:
        """A place in the queue, or `Busy` at once."""
        if not self._places.acquire(blocking=False):
            raise Busy
        try:
            yield
        finally:
            self._places.release()

    @contextmanager
    def turn(self) -> Iterator[None]:
        """Wait until nobody else is being scored."""
        with self._turn:
            yield


def _household(address: str) -> str:
    """One home owns 2^64 IPv6 addresses, so those count as one."""
    try:
        parsed = ip_address(address)
    except ValueError:
        return address
    if isinstance(parsed, IPv6Address):
        return str(parsed.ipv4_mapped or int(parsed) >> 64)
    return address


class Limiter:
    """Counts in memory. A day is a UTC day, so it ends at 07:00 in Jakarta."""

    def __init__(
        self,
        per_minute: int,
        per_day: int,
        total_per_day: int,
        now: Callable[[], float] = time.time,
    ):
        self._per_minute, self._per_day, self._total = per_minute, per_day, total_per_day
        self._now, self._lock = now, threading.Lock()
        self._day = 0
        # Only accepted requests are kept, so there are never more than `total_per_day`.
        self._accepted: dict[str, list[float]] = {}

    def take(self, address: str) -> int | None:
        """Count one request. If it is not allowed: the seconds to wait, and it is not counted."""
        with self._lock:
            now = self._now()
            if int(now // DAY) != self._day:
                self._day, self._accepted = int(now // DAY), {}
            mine = self._accepted.get(_household(address), [])
            everyone = sum(map(len, self._accepted.values()))
            if len(mine) >= self._per_day or everyone >= self._total:
                return ceil(DAY - now % DAY)
            recent = [then for then in mine if now - then < MINUTE]
            if len(recent) >= self._per_minute:
                return max(1, ceil(recent[0] + MINUTE - now))
            self._accepted[_household(address)] = [*mine, now]
            return None
