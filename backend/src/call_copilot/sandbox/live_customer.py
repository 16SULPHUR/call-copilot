"""You answer the phone, and Gemini plays the customer.

How: while such a call goes on, a connection to Gemini stays open. Your voice goes in, and the
customer's voice comes out. Gemini also writes down both sides, and those lines go to `calls.hear`,
as the lines of a recorded call do. So the copilot can't tell the difference.

This is the only place where an AI speaks, and it speaks as the *customer*, for practice. It never
takes the support person's side.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from typing import Any, Protocol
from uuid import UUID

from google import genai
from google.genai import types

from call_copilot.calls import phone
from call_copilot.calls.service import CallService
from call_copilot.calls.tables import CallStatus, Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN
from call_copilot.errors import ConflictError
from call_copilot.sandbox.line import PhoneLine
from call_copilot.sandbox.recordings import like_a_phone, seconds
from call_copilot.sandbox.roles import role
from call_copilot.sandbox.samples import SampleCompany

log = logging.getLogger(__name__)

RETRY_SECONDS = 2
MICROPHONE = "audio/pcm;rate=16000"  # what frontend/src/sandbox/microphone.ts sends
CUT_OFF = "The customer's line was cut: Gemini isn't answering, or its free limit is used up."


class Conversation(Protocol):
    """An open connection to Gemini, as far as we use it."""

    async def send_realtime_input(self, *, audio: types.Blob) -> None: ...

    def receive(self) -> AsyncIterator[types.LiveServerMessage]:
        """What comes back, until the customer has finished speaking."""
        ...


Dial = Callable[[str, str], AbstractAsyncContextManager[Any]]  # a role and a voice, to a connection


def gemini(key: str, model: str) -> Dial:
    # Live conversations are only in the version of Google's service called v1beta.
    client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta"))

    def dial(role: str, voice: str) -> AbstractAsyncContextManager[Any]:
        ready_made = types.PrebuiltVoiceConfig(voice_name=voice)
        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=role,
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(prebuilt_voice_config=ready_made)
            ),
            # Write down both sides. Don't add a language: with "en-IN" it translated the Hindi.
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
        )
        return client.aio.live.connect(model=model, config=config)

    return dial


class LiveCustomer:
    def __init__(
        self,
        dial: Dial,
        company: SampleCompany,
        calls: CallService,
        updates: LiveUpdates,
        line: PhoneLine,
        settings: Settings,
    ) -> None:
        self._dial = dial
        self._company = company
        self._calls = calls
        self._updates = updates
        self._line = line
        self._settings = settings

    async def run(self) -> None:
        """Runs beside the web server for as long as the backend does (started in app.py)."""
        while True:
            try:
                await self._wait_for_calls()
            except DATABASE_DOWN as error:
                log.error("the live customer waits for the database: %s", type(error).__name__)
                await asyncio.sleep(RETRY_SECONDS)

    async def _wait_for_calls(self) -> None:
        served: UUID | None = None
        with self._updates.subscribe() as news:
            while True:
                call = await news.get()
                if call.id == served or call.id != self._line.live_call:
                    continue
                if call.status is not CallStatus.ACTIVE:
                    continue
                served = call.id
                talking = asyncio.create_task(self._talk(call))
                hanging_up = asyncio.create_task(_until_over(call, news))
                try:
                    await asyncio.wait({talking, hanging_up}, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    talking.cancel()
                    hanging_up.cancel()
                    await asyncio.gather(talking, hanging_up, return_exceptions=True)
                    self._line.stop_listening()

    async def _talk(self, call: Call) -> None:
        caller = phone.standard(call.phone, self._settings.phone_country)
        instructions = role(self._company, caller)
        if instructions is None:
            return
        try:
            async with self._dial(instructions, self._company.voices[caller].voice) as gemini:
                # Three things at once. If one of them fails, the others are stopped as well.
                async with asyncio.TaskGroup() as group:
                    lines = asyncio.Queue[tuple[float, Speaker, str]]()
                    group.create_task(self._send_microphone(gemini))
                    group.create_task(self._receive(gemini, lines))
                    group.create_task(self._write_down(call.id, lines))
        except Exception as error:
            # The library has many kinds of errors, also for "the connection just ended". For us
            # they all mean the same. The person can still finish the form and end the call.
            log.warning("call %s: the live customer is gone: %s", call.id, _cause(error))
            self._line.show_problem(CUT_OFF)

    async def _send_microphone(self, gemini: Conversation) -> None:
        microphone = self._line.listen()
        while True:
            sound = await microphone.get()
            await gemini.send_realtime_input(audio=types.Blob(data=sound, mime_type=MICROPHONE))

    async def _receive(
        self, gemini: Conversation, lines: "asyncio.Queue[tuple[float, Speaker, str]]"
    ) -> None:
        """Play the customer's voice, and collect the words of both people into whole lines."""
        you, customer = "", ""
        rest = b""  # sound comes in pieces, and a piece may end between two samples
        spoken = 0.0  # when everything we played so far has been heard
        while True:
            silent = True
            async for message in gemini.receive():
                silent = False
                content = message.server_content
                if content is None:
                    continue
                if content.input_transcription:
                    you += content.input_transcription.text or ""
                if content.output_transcription:
                    customer += content.output_transcription.text or ""
                parts = content.model_turn.parts if content.model_turn else None
                if (parts or customer) and you.strip():
                    # The customer answers, so you have finished your sentence.
                    lines.put_nowait((0, Speaker.SUPPORT, you.strip()))
                    you = ""
                for part in parts or []:
                    if part.inline_data and part.inline_data.data:
                        rest += part.inline_data.data
                        whole = len(rest) // 6 * 6
                        sound, rest = like_a_phone(rest[:whole]), rest[whole:]
                        self._line.play(sound)
                        # Sound arrives faster than it is spoken, so it lines up behind the rest.
                        spoken = max(spoken, time.monotonic()) + seconds(sound)
                if content.interrupted:  # you started talking, so the customer stops
                    self._line.hush()
                    spoken = 0
                if (content.interrupted or content.turn_complete) and customer.strip():
                    lines.put_nowait((spoken, Speaker.CUSTOMER, customer.strip()))
                    customer = ""
            if silent:
                raise ConnectionError("no answer")  # closed, or we would ask again for ever

    async def _write_down(
        self, call_id: UUID, lines: "asyncio.Queue[tuple[float, Speaker, str]]"
    ) -> None:
        """A line appears once it was heard, as in a real call, not when Gemini has made it up."""
        while True:
            moment, speaker, text = await lines.get()
            await asyncio.sleep(max(0, moment - time.monotonic()))
            try:
                await self._calls.hear(call_id, speaker, text)
            except ConflictError:
                return  # they hung up at this very moment


async def _until_over(call: Call, news: "asyncio.Queue[Call]") -> None:
    while True:
        latest = await news.get()
        if latest.id != call.id or latest.status is not CallStatus.ACTIVE:
            return


def _cause(error: BaseException) -> str:
    """Only kinds of errors and codes. The messages could contain what somebody said."""
    if isinstance(error, BaseExceptionGroup):
        return ", ".join(_cause(e) for e in error.exceptions)
    return f"{type(error).__name__} {getattr(error, 'code', '')}".strip()
