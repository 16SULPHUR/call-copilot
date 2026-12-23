"""Plays the sample calls line by line, as if two people were talking.

How: the player listens to live updates, exactly like an open screen does. When it sees that a call
was answered, it "says" the next line with `calls.hear`, waits, and says the one after that.

Why this way: the rest of the backend doesn't know the player exists. Later, a program that turns
real speech into text can take its place, and calls/service.py stays as it is.
"""

import asyncio
import logging

from call_copilot.calls import phone
from call_copilot.calls.service import Call, CallService, ConflictError
from call_copilot.calls.tables import CallStatus
from call_copilot.calls.updates import LiveUpdates
from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN
from call_copilot.sandbox.sample_calls import SAMPLE_CALLS, ScriptLine

log = logging.getLogger(__name__)

LETTERS_PER_SECOND = 15  # roughly how fast people talk
RETRY_SECONDS = 2


class CallPlayer:
    def __init__(self, calls: CallService, updates: LiveUpdates, settings: Settings) -> None:
        self._calls = calls
        self._updates = updates
        self._settings = settings

    async def run(self) -> None:
        """Runs beside the web server for as long as the backend does (started in app.py)."""
        while True:
            try:
                await self._play()
            except DATABASE_DOWN as error:
                # Nobody is waiting for an answer from this loop. Without this, it would stop for
                # good after one database problem, and nobody would notice until the next call.
                log.error("the sample call is waiting for the database: %s", type(error).__name__)
                await asyncio.sleep(RETRY_SECONDS)

    async def _play(self) -> None:
        with self._updates.subscribe() as news:
            call = await self._calls.current()
            while True:
                line = self._next_line(call)
                if call is None or line is None:
                    call = await news.get()  # nothing to say, so wait until something changes
                    continue
                # A line appears once it has been said, so first wait as long as saying it takes.
                await asyncio.sleep(len(line.text) / LETTERS_PER_SECOND / self._settings.play_speed)
                try:
                    call = await self._calls.hear(call.id, line.speaker, line.text)
                except ConflictError:
                    call = None  # someone hung up in the middle of this line

    def _next_line(self, call: Call | None) -> ScriptLine | None:
        """What to say now, or None if there is nothing to say.

        The player doesn't remember where it was. It counts the lines that are already saved, so
        after a restart it carries on in the middle of the call, without repeating anything.
        """
        if call is None or call.status is not CallStatus.ACTIVE:
            return None
        number = phone.standard(call.phone, self._settings.phone_country)
        conversation = SAMPLE_CALLS.get(number, [])  # nothing for a number we didn't write
        said = len(call.transcript)
        return conversation[said] if said < len(conversation) else None
