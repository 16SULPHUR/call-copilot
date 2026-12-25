"""Plays the sample calls line by line, as if two people were talking.

How: the player listens to live updates, exactly like an open screen does. When it sees that a call
was answered, it plays the recording of the next line, waits until the last word, and reports the
line with `calls.hear`. Then it goes on with the one after that.

Why this way: the rest of the backend doesn't know the player exists. Later, a program that turns
real speech into text can take its place, and calls/service.py stays as it is.
"""

import asyncio
import logging
from contextlib import suppress

from call_copilot.calls import phone
from call_copilot.calls.service import CallService
from call_copilot.calls.tables import CallStatus
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN
from call_copilot.errors import ConflictError
from call_copilot.sandbox.line import PhoneLine
from call_copilot.sandbox.recordings import recording, seconds
from call_copilot.sandbox.samples import SampleCompany, ScriptLine

log = logging.getLogger(__name__)

LETTERS_PER_SECOND = 15  # roughly how fast people talk, for a line without a recording
PAUSE = 0.45  # seconds between two lines. People need a moment to react
RETRY_SECONDS = 2


class CallPlayer:
    def __init__(
        self,
        company: SampleCompany,
        calls: CallService,
        updates: LiveUpdates,
        line: PhoneLine,
        settings: Settings,
    ) -> None:
        self._company = company
        self._calls = calls
        self._phone_line = line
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
                if changed := await self._say(call, line, news):
                    call = changed
                    continue
                try:
                    call = await self._calls.hear(call.id, line.speaker, line.text)
                except ConflictError:
                    call = None  # someone hung up in the middle of this line

    async def _say(self, call: Call, line: ScriptLine, news: "asyncio.Queue[Call]") -> Call | None:
        """Play one line and wait until it is over. If they hang up first, return the news."""
        speed = self._settings.play_speed
        caller = self._caller(call)
        sound = recording(caller, line, self._company.voices[caller])
        length = seconds(sound) if sound else len(line.text) / LETTERS_PER_SECOND
        if changed := await _hung_up(call, news, PAUSE / speed):
            return changed
        if sound and speed == 1:  # faster than that, nobody could follow it
            self._phone_line.play(sound)
        changed = await _hung_up(call, news, length / speed)
        if changed:
            self._phone_line.hush()
        return changed

    def _caller(self, call: Call) -> str | None:
        return phone.standard(call.phone, self._settings.phone_country)

    def _next_line(self, call: Call | None) -> ScriptLine | None:
        """What to say now, or None if there is nothing to say.

        The player doesn't remember where it was. It counts the lines that are already saved, so
        after a restart it carries on in the middle of the call, without repeating anything.
        """
        if call is None or call.status is not CallStatus.ACTIVE:
            return None
        if call.id == self._phone_line.live_call:
            return None  # a person is talking, see live_customer.py
        # Nothing for a number we didn't write.
        conversation = self._company.calls.get(self._caller(call), [])
        said = len(call.transcript)
        # After a restart nobody remembers which call was a live one. But then people have said
        # something that isn't in the script.
        if [line.text for line in call.transcript] != [line.text for line in conversation[:said]]:
            return None
        return conversation[said] if said < len(conversation) else None


async def _hung_up(call: Call, news: "asyncio.Queue[Call]", wait: float) -> Call | None:
    """Wait this many seconds, but stop at once if the call ends. Then return what is new."""
    with suppress(TimeoutError):
        async with asyncio.timeout(wait):
            while True:
                latest = await news.get()
                if latest.id != call.id or latest.status is not CallStatus.ACTIVE:
                    return latest
    return None
