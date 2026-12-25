"""You answer the phone, and Gemini plays the customer. Here a stand-in plays Gemini."""

import asyncio
import time
from array import array
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi.testclient import TestClient
from google.genai import types

from call_copilot.app import create_app
from call_copilot.calls.service import CallService
from call_copilot.calls.tables import Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.config import Settings
from call_copilot.sandbox.line import HUSH, LISTEN, STOP_LISTENING, PhoneLine
from call_copilot.sandbox.live_customer import CUT_OFF, LiveCustomer
from call_copilot.sandbox.player import CallPlayer
from call_copilot.sandbox.recordings import CUSTOMERS
from call_copilot.sandbox.roles import ROLES
from call_copilot.sandbox.sample_calls import SAMPLE_CALLS
from tests.test_calls import ring
from tests.test_player import SUNITA
from tests.test_transcript import run


def spoken(seconds: float) -> bytes:
    return array("h", [900] * int(24_000 * seconds)).tobytes()


def message(
    you: str = "",
    customer: str = "",
    sound: bytes = b"",
    interrupted: bool = False,
    done: bool = False,
) -> types.LiveServerMessage:
    blob = types.Blob(data=sound, mime_type="audio/pcm")
    return types.LiveServerMessage(
        server_content=types.LiveServerContent(
            input_transcription=types.Transcription(text=you) if you else None,
            output_transcription=types.Transcription(text=customer) if customer else None,
            model_turn=types.Content(parts=[types.Part(inline_data=blob)]) if sound else None,
            interrupted=interrupted or None,
            turn_complete=done or None,
        )
    )


class PretendGemini:
    def __init__(self) -> None:
        self.role = self.voice = ""
        self.connected = False
        self.heard: asyncio.Queue[bytes | None] = asyncio.Queue()
        self.says: asyncio.Queue[types.LiveServerMessage | None] = asyncio.Queue()

    @asynccontextmanager
    async def dial(self, role: str, voice: str) -> AsyncIterator["PretendGemini"]:
        self.role, self.voice, self.connected = role, voice, True
        try:
            yield self
        finally:
            self.connected = False

    async def send_realtime_input(self, *, audio: types.Blob) -> None:
        self.heard.put_nowait(audio.data)

    async def receive(self) -> AsyncIterator[types.LiveServerMessage]:
        while said := await self.says.get():  # None: the connection is closed
            yield said
            if said.server_content and said.server_content.turn_complete:
                return


Scenario = Callable[
    [CallService, PretendGemini, PhoneLine, "asyncio.Queue[bytes | str]", Call], Awaitable[None]
]


def on_a_live_call(settings: Settings, scenario: Scenario) -> None:
    async def start(calls: CallService, updates: LiveUpdates) -> None:
        line, ai = PhoneLine(), PretendGemini()
        customer = LiveCustomer(ai.dial, calls, updates, line, settings)
        # The player of recordings runs as well, and must stay out of it.
        fast = settings.model_copy(update={"play_speed": 1_000_000})
        jobs = [
            asyncio.create_task(customer.run()),
            asyncio.create_task(CallPlayer(calls, updates, line, fast).run()),
        ]
        with line.connect() as loudspeaker:
            async with asyncio.timeout(20):
                call = await calls.ring(SUNITA)
                line.live_call = call.id
                await calls.answer(call.id)
                assert await loudspeaker.get() == LISTEN
                await scenario(calls, ai, line, loudspeaker, call)
        assert not any(job.done() for job in jobs)
        for job in jobs:
            job.cancel()

    run(settings, start)


async def transcript(calls: CallService, length: int) -> list[tuple[Speaker, str]]:
    while True:
        call = await calls.current()
        if call and len(call.transcript) >= length:
            return [(line.speaker, line.text) for line in call.transcript]
        await asyncio.sleep(0.01)


def test_a_conversation_becomes_lines_in_the_right_order(settings: Settings) -> None:
    async def scenario(
        calls: CallService,
        ai: PretendGemini,
        line: PhoneLine,
        out: "asyncio.Queue[bytes | str]",
        call: Call,
    ) -> None:
        assert "Sunita Rao" in ai.role
        assert ai.voice == CUSTOMERS[SUNITA].voice
        line.hear(b"my voice")
        assert await ai.heard.get() == b"my voice"

        ai.says.put_nowait(message(you="नमस्ते, "))
        ai.says.put_nowait(message(you="कौन?"))
        ai.says.put_nowait(message(customer="सुनीता ", sound=spoken(0.3)))
        ai.says.put_nowait(message(customer="राव।", sound=spoken(0.3)))
        began = time.monotonic()
        ai.says.put_nowait(message(done=True))
        assert await transcript(calls, 2) == [
            (Speaker.SUPPORT, "नमस्ते, कौन?"),
            (Speaker.CUSTOMER, "सुनीता राव।"),
        ]
        # Her line appears after she has said it, and not when the sound arrived.
        assert time.monotonic() - began > 0.5
        first, second = await out.get(), await out.get()
        assert isinstance(first, bytes) and isinstance(second, bytes)
        assert len(first + second) == 0.6 * 8000 * 2  # as on a phone line

    on_a_live_call(settings, scenario)


def test_you_can_interrupt_the_customer(settings: Settings) -> None:
    async def scenario(
        calls: CallService,
        ai: PretendGemini,
        line: PhoneLine,
        out: "asyncio.Queue[bytes | str]",
        call: Call,
    ) -> None:
        ai.says.put_nowait(message(customer="Bahut lambi kahani", sound=spoken(60)))
        ai.says.put_nowait(message(interrupted=True))
        assert isinstance(await out.get(), bytes)
        assert await out.get() == HUSH
        async with asyncio.timeout(5):  # not after the 60 seconds nobody heard
            assert await transcript(calls, 1) == [(Speaker.CUSTOMER, "Bahut lambi kahani")]

    on_a_live_call(settings, scenario)


def test_hanging_up_switches_the_microphone_off(settings: Settings) -> None:
    async def scenario(
        calls: CallService,
        ai: PretendGemini,
        line: PhoneLine,
        out: "asyncio.Queue[bytes | str]",
        call: Call,
    ) -> None:
        assert ai.connected
        await calls.end(call.id)
        assert await out.get() == STOP_LISTENING
        assert not ai.connected
        line.hear(b"private")
        await asyncio.sleep(0.05)
        assert ai.heard.empty()

    on_a_live_call(settings, scenario)


def test_the_person_is_told_when_gemini_is_gone(settings: Settings) -> None:
    async def scenario(
        calls: CallService,
        ai: PretendGemini,
        line: PhoneLine,
        out: "asyncio.Queue[bytes | str]",
        call: Call,
    ) -> None:
        ai.says.put_nowait(None)
        assert [await out.get(), await out.get()] == [CUT_OFF, STOP_LISTENING]
        # The call itself goes on, and the recording doesn't suddenly take over.
        await calls.hear(call.id, Speaker.CUSTOMER, "Hello?")
        await asyncio.sleep(0.1)
        assert await transcript(calls, 1) == [(Speaker.CUSTOMER, "Hello?")]

    on_a_live_call(settings, scenario)


def test_after_a_restart_no_recording_mixes_into_a_live_call(settings: Settings) -> None:
    fast = settings.model_copy(update={"play_speed": 1_000_000})

    async def scenario(calls: CallService, updates: LiveUpdates) -> None:
        call = await calls.answer((await calls.ring(SUNITA)).id)
        await calls.hear(call.id, Speaker.SUPPORT, "Not in the script")
        playing = asyncio.create_task(CallPlayer(calls, updates, PhoneLine(), fast).run())
        await asyncio.sleep(0.2)
        assert len(await transcript(calls, 1)) == 1
        playing.cancel()

    run(fast, scenario)


def test_a_refreshed_screen_gets_its_microphone_back() -> None:
    line = PhoneLine()
    line.listen()
    with line.connect() as first:
        assert first.get_nowait() == LISTEN
        with line.connect() as second:
            assert [first.get_nowait(), first.get_nowait()] == [HUSH, STOP_LISTENING]
            assert second.get_nowait() == LISTEN


def test_old_sound_makes_room_for_new() -> None:
    line = PhoneLine()
    microphone = line.listen()
    for number in range(200):
        line.hear(bytes([number]))
    assert microphone.get_nowait() == bytes([150])


def test_the_whole_way_from_the_browser(client: TestClient, settings: Settings) -> None:
    """`client` only makes sure that there are no old calls, and that we are signed in."""
    ai = PretendGemini()
    with TestClient(create_app(settings, dial=ai.dial), cookies=client.cookies) as backend:
        assert backend.get("/api/sandbox/callers").json()["can_talk"]
        with backend.websocket_connect("/api/sandbox/line") as screen:
            reply = backend.post("/api/sandbox/calls", json={"phone": SUNITA, "live": True})
            backend.post(f"/api/calls/{reply.json()['id']}/answer")
            assert screen.receive_text() == LISTEN
            screen.send_bytes(b"hello")
            backend.post(f"/api/calls/{reply.json()['id']}/end")
            assert screen.receive_text() == STOP_LISTENING
    assert ai.heard.get_nowait() == b"hello"


def test_without_a_key_you_cannot_talk(client: TestClient) -> None:
    assert not client.get("/api/sandbox/callers").json()["can_talk"]
    refused = client.post("/api/sandbox/calls", json={"phone": SUNITA, "live": True})
    assert refused.status_code == 409
    assert "Gemini key" in refused.json()["detail"]
    ring(client, SUNITA)  # recorded calls still work


def test_every_sample_caller_has_a_role() -> None:
    assert set(ROLES) == set(SAMPLE_CALLS) == set(CUSTOMERS)
