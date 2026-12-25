"""The recorded voices: every line has one, and calls are cut in the right places."""

import asyncio
from array import array

import pytest
from fastapi.testclient import TestClient

from call_copilot.app import create_app
from call_copilot.calls.service import CallService
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.config import Settings
from call_copilot.sandbox import player
from call_copilot.sandbox.line import HUSH, STOP_LISTENING, PhoneLine
from call_copilot.sandbox.recordings import RATE, cut, like_a_phone, recording, seconds
from call_copilot.sandbox.sample_calls import SAMPLE_CALLS
from tests.test_calls import ring
from tests.test_player import SUNITA
from tests.test_transcript import answered_call, run


def words(length: float) -> list[int]:
    return [5000, -5000] * int(length * RATE / 2)


def silence(length: float) -> list[int]:
    return [20] * int(length * RATE)


def test_every_line_has_a_recording() -> None:
    """After changing a line, run `python -m call_copilot record`."""
    for caller, conversation in SAMPLE_CALLS.items():
        for line in conversation:
            sound = recording(caller, line)
            assert sound is not None, line.text
            assert 0.3 < seconds(sound) < 12, line.text


def test_a_call_is_cut_between_its_lines() -> None:
    #              "one", a breath, "more"            the pause      "two"
    samples = words(1) + silence(0.3) + words(1) + silence(0.8) + words(1.5) + silence(1)
    pieces = cut(array("h", samples).tobytes(), ["x" * 25, "y" * 20])
    assert pieces is not None
    first, second = (seconds(piece) for piece in pieces)
    assert first == pytest.approx(2.35, abs=0.1)  # the breath stays in
    assert second == pytest.approx(1.55, abs=0.1)  # the silence at the end is gone


def test_a_long_breath_inside_a_line_is_not_a_cut() -> None:
    samples = words(2) + silence(0.6) + words(2) + silence(0.5) + words(0.4)
    pieces = cut(array("h", samples).tobytes(), ["x" * 66, "y" * 7])
    assert pieces is not None
    assert [seconds(piece) for piece in pieces] == pytest.approx([4.65, 0.45], abs=0.02)


def test_a_wrong_cut_is_refused() -> None:
    samples = words(3) + silence(0.5) + words(0.2)
    assert cut(array("h", samples).tobytes(), ["x" * 20, "y" * 40]) is None  # 40 letters in 0.2 s
    assert cut(array("h", words(2)).tobytes(), ["x" * 20, "y" * 20]) is None  # no pause at all
    assert cut(b"", ["x"]) is None


def test_three_samples_become_their_average() -> None:
    sound = array("h", [3, 6, 9, -32768, -32768, -32768, 1]).tobytes()
    assert array("h", like_a_phone(sound)).tolist() == [6, -32768]


def test_a_line_appears_after_it_was_heard_and_hanging_up_is_immediate(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(player, "PAUSE", 0.05)
    slow = settings.model_copy(update={"play_speed": 1})

    async def scenario(calls: CallService, updates: LiveUpdates) -> None:
        line = PhoneLine()
        first = recording(SUNITA, SAMPLE_CALLS[SUNITA][0])
        with line.connect() as loudspeaker:
            playing = asyncio.create_task(player.CallPlayer(calls, updates, line, slow).run())
            call = await answered_call(calls)
            assert await loudspeaker.get() == first
            # The first line takes seconds, so nothing was "said" yet. Then we hang up.
            ended: Call = await calls.end(call.id)
            assert ended.transcript == []
            async with asyncio.timeout(1):
                assert await loudspeaker.get() == HUSH
            playing.cancel()

    run(slow, scenario)


def test_only_the_newest_screen_gets_the_sound() -> None:
    line = PhoneLine()
    line.play(b"lost")  # nobody is connected
    with line.connect() as old:
        line.play(b"1")
        with line.connect() as new:
            line.play(b"2")
        assert [old.get_nowait() for _ in range(3)] == [b"1", HUSH, STOP_LISTENING]
        assert new.get_nowait() == b"2"
        assert old.empty()


def test_the_sound_reaches_the_browser(client: TestClient, settings: Settings) -> None:
    """`client` only makes sure that there are no old calls, and that we are signed in."""
    slow = settings.model_copy(update={"play_speed": 1})
    with (
        TestClient(create_app(slow), cookies=client.cookies) as backend,
        backend.websocket_connect("/api/sandbox/line") as screen,
    ):
        call = ring(backend, SUNITA)
        backend.post(f"/api/calls/{call['id']}/answer")
        assert screen.receive_bytes() == recording(SUNITA, SAMPLE_CALLS[SUNITA][0])
        backend.post(f"/api/calls/{call['id']}/end")
        assert screen.receive_text() == HUSH
