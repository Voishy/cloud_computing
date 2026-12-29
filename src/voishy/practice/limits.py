"""A limit for each address."""

import threading
import time
from collections.abc import Callable
from ipaddress import IPv6Address, ip_address
from math import ceil

MINUTE, DAY = 60, 86_400


def household(address: str) -> str:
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
            mine = self._accepted.get(household(address), [])
            everyone = sum(map(len, self._accepted.values()))
            if len(mine) >= self._per_day or everyone >= self._total:
                return ceil(DAY - now % DAY)
            recent = [then for then in mine if now - then < MINUTE]
            if len(recent) >= self._per_minute:
                return max(1, ceil(recent[0] + MINUTE - now))
            self._accepted[household(address)] = [*mine, now]
            return None

    def give_back(self, address: str) -> None:
        """The last request of this address was not its fault, so it does not count."""
        with self._lock:
            mine = self._accepted.get(household(address), [])
            if mine:
                mine.pop()
            if not mine:
                self._accepted.pop(household(address), None)
