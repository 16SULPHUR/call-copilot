"""The simulated phone line: it carries sound, and nothing else.

Why it is separate from the live updates about a call: with a real phone, sound also takes its own
way. The copilot works with the transcript and doesn't need the sound at all, so everything here
can be replaced by a real phone company without touching the rest.

What travels on it: samples, 2 bytes each. To the screen 8,000 a second, like the recordings, and
from the microphone 16,000, because that is what Gemini wants to hear. Text is never sound:

    "hush"            be silent now, and forget what hasn't been played yet
    "listen"          switch the microphone on
    "stop listening"  and off again
    anything else     a problem to show to the person
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

HUSH = "hush"
LISTEN = "listen"
STOP_LISTENING = "stop listening"
LONGEST_BACKLOG = 50  # pieces from the microphone. Older ones are of no use in a conversation


class PhoneLine:
    def __init__(self) -> None:
        self._loudspeaker: asyncio.Queue[bytes | str] | None = None
        self._microphone: asyncio.Queue[bytes] | None = None
        # The newest call that you answer yourself. All others are played from recordings.
        self.live_call: UUID | None = None

    @contextmanager
    def connect(self) -> Iterator["asyncio.Queue[bytes | str]"]:
        """A screen connects, and gets the sound until the block ends.

        Only the newest screen gets it. In two open tabs you would hear everything twice.
        """
        loudspeaker = asyncio.Queue[bytes | str]()
        if self._loudspeaker:
            self._loudspeaker.put_nowait(HUSH)
            self._loudspeaker.put_nowait(STOP_LISTENING)
        self._loudspeaker = loudspeaker
        if self._microphone:
            loudspeaker.put_nowait(LISTEN)  # this screen was refreshed in the middle of a call
        try:
            yield loudspeaker
        finally:
            if self._loudspeaker is loudspeaker:  # a newer screen may have taken over
                self._loudspeaker = None

    def play(self, sound: bytes) -> None:
        self._send(sound)

    def hush(self) -> None:
        self._send(HUSH)

    def show_problem(self, problem: str) -> None:
        self._send(problem)

    def listen(self) -> "asyncio.Queue[bytes]":
        """Switch the microphone on. Its sound arrives in the queue."""
        self._microphone = asyncio.Queue(LONGEST_BACKLOG)
        self._send(LISTEN)
        return self._microphone

    def stop_listening(self) -> None:
        self._microphone = None
        self._send(STOP_LISTENING)

    def hear(self, sound: bytes) -> None:
        """A piece of sound from the person's microphone. Nobody stores it."""
        if self._microphone:
            if self._microphone.full():
                self._microphone.get_nowait()
            self._microphone.put_nowait(sound)

    def _send(self, message: bytes | str) -> None:
        """Without a screen it is lost, like talking into a phone that isn't connected."""
        if self._loudspeaker:
            self._loudspeaker.put_nowait(message)
