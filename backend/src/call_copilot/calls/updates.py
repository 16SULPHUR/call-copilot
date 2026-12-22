"""Passes news about the call to every open screen, the moment it happens.

How: each open screen has its own waiting line (a queue). `publish` puts the newest call in every
line, and each screen's connection takes it out and sends it. See `live` in api/calls.py.

The lines are kept in this program's memory, so all screens must be connected to the same backend
program. If we ever run several, they would share news through Redis, and only this file changes.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # only for the type checker; importing it for real would go round in a circle
    from call_copilot.calls.service import Call


class LiveUpdates:
    def __init__(self) -> None:
        self._screens: set[asyncio.Queue[Call]] = set()

    @contextmanager
    def subscribe(self) -> Iterator["asyncio.Queue[Call]"]:
        """`with updates.subscribe() as queue:` listens until the block ends, even on an error."""
        # Room for one item is enough. Each update is the complete call, so if a screen is slow, the
        # one it hasn't read yet is out of date anyway.
        queue: asyncio.Queue[Call] = asyncio.Queue(maxsize=1)
        self._screens.add(queue)
        try:
            yield queue
        finally:
            self._screens.discard(queue)

    def publish(self, call: "Call") -> None:
        for queue in self._screens:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(call)
