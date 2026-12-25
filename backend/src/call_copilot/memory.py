"""Remembers what a company's system told us, so that we don't ask the same thing every second."""

import logging
import time
from collections.abc import Awaitable, Callable

from call_copilot.directory import CompanyDownError

log = logging.getLogger(__name__)

REMEMBER_SECONDS = 60


class Memory[Key, Answer]:
    """Remembers recent answers for a minute.

    Why: during a call, every spoken line sends the whole call to the screen again. Asking the
    company's system each time would make the transcript stutter, and soon exceed its limit.

    If the system stops responding during a call, the last answer stays in use. Details that are a
    few minutes old help the support person more than an error message.
    """

    SIZE = 50  # forgets the oldest beyond this, so private details don't pile up

    def __init__(self) -> None:
        self._known: dict[Key, tuple[float, Answer]] = {}
        self._changes = 0

    def forget(self, key: Key) -> None:
        """Something changed, so ask again next time."""
        self._known.pop(key, None)
        self._changes += 1

    async def get(self, key: Key, ask: Callable[[Key], Awaitable[Answer]]) -> Answer:
        known = self._known.get(key)
        if known and time.monotonic() - known[0] < REMEMBER_SECONDS:
            return known[1]
        changes = self._changes
        try:
            answer = await ask(key)
        except CompanyDownError:
            if known is None:
                raise
            log.warning("using what we were told earlier: the company's system doesn't answer")
            answer = known[1]  # good for another minute, so that not every line waits in vain
        if changes != self._changes:
            return answer  # something changed while we were asking, so this may be out of date
        self._known.pop(key, None)  # so that it goes to the end, where the newest are
        self._known[key] = (time.monotonic(), answer)
        if len(self._known) > self.SIZE:
            del self._known[next(iter(self._known))]
        return answer
