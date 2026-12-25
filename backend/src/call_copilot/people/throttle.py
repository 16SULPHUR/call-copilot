"""Slows down people who try too often: passwords at the sign-in page, or one demo after another.

Kept in memory, because it is only about the last few minutes. A restart forgets it, which is fine.
With several backends side by side, it would move to Redis.
"""

import time
from collections import deque

FORGET_AT = 10_000  # keys. Without a limit, an attacker could fill the memory with made-up ones


class TooOftenError(Exception):
    """Too many tries. The message is shown to the person."""


class Throttle:
    def __init__(self, tries: int, minutes: int, message: str) -> None:
        self._tries = tries
        self._seconds = minutes * 60
        self._message = message
        self._seen: dict[str, deque[float]] = {}

    def check(self, key: str) -> None:
        """Raises `TooOftenError` if this key has used up its tries."""
        recent = self._recent(key)
        if len(recent) >= self._tries:
            raise TooOftenError(self._message)

    def count(self, key: str) -> None:
        if len(self._seen) >= FORGET_AT:
            self._seen.pop(next(iter(self._seen)))  # the oldest key
        self._seen.setdefault(key, deque()).append(time.monotonic())

    def forget(self, key: str) -> None:
        self._seen.pop(key, None)

    def _recent(self, key: str) -> deque[float]:
        times = self._seen.get(key, deque())
        while times and time.monotonic() - times[0] > self._seconds:
            times.popleft()
        return times
