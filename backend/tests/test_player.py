"""The sample calls, and the player that speaks them.

Here a whole conversation takes a moment, because the player is set to talk a million times faster.
The tests wait for a message, however long that takes, and not for a fixed time that might be too
short on a busy computer. Only the test that expects silence can't do that.
"""

import asyncio
import time
from collections.abc import Iterator
from contextlib import suppress
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from call_copilot.app import create_app
from call_copilot.calls import phone
from call_copilot.calls.service import CallService
from call_copilot.calls.tables import Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.config import Settings
from call_copilot.sandbox import player
from call_copilot.sandbox.demo_data import SAMPLE_CALLERS
from call_copilot.sandbox.line import PhoneLine
from call_copilot.sandbox.sample_calls import SAMPLE_CALLS, script
from tests.conftest import skip_summaries
from tests.test_calls import ring
from tests.test_live import LIVE
from tests.test_transcript import answered_call, run

SUNITA = "+919000000001"


@pytest.fixture
def fast(settings: Settings) -> Settings:
    return settings.model_copy(update={"play_speed": 1_000_000})


@pytest.fixture
def fast_client(client: TestClient, fast: Settings) -> Iterator[TestClient]:
    # `client` only makes sure that there are no old calls, and that we are signed in.
    with TestClient(create_app(fast), cookies=client.cookies) as fast_client:
        yield fast_client


def said(call: dict[str, Any]) -> list[tuple[str, str]]:
    return [(line["speaker"], line["text"]) for line in call["transcript"]]


def written(number: str | None) -> list[tuple[str, str]]:
    return [(line.speaker.value, line.text) for line in SAMPLE_CALLS[number]]


def test_the_screen_sees_the_conversation_grow_line_by_line(fast_client: TestClient) -> None:
    whole = written(SUNITA)
    with fast_client.websocket_connect(LIVE) as screen:
        screen.receive_json()
        call = ring(fast_client, SUNITA)
        assert screen.receive_json()["transcript"] == []  # nobody talks while it rings
        fast_client.post(f"/api/calls/{call['id']}/answer")

        heard: list[tuple[str, str]] = []
        while len(heard) < len(whole):
            now = said(screen.receive_json())
            # It only ever grows. What was already on the screen never changes or moves.
            assert now[: len(heard)] == heard
            heard = now
    assert heard == whole


async def until_finished(
    calls: CallService, updates: LiveUpdates, settings: Settings, line: PhoneLine | None = None
) -> Call:
    """Start a player, wait until Sunita's conversation is complete, and stop the player."""
    with updates.subscribe() as screen:
        playing = asyncio.create_task(
            player.CallPlayer(calls, updates, line or PhoneLine(), settings).run()
        )
        call = await screen.get()
        while len(call.transcript) < len(SAMPLE_CALLS[SUNITA]):
            call = await screen.get()
        playing.cancel()
        with suppress(asyncio.CancelledError):
            await playing
    return call


def test_carries_on_where_it_was_after_a_restart(fast: Settings) -> None:
    async def scenario(calls: CallService, updates: LiveUpdates) -> None:
        call = await answered_call(calls)
        for line in SAMPLE_CALLS[SUNITA][:3]:
            await calls.hear(call.id, line.speaker, line.text)
        # A new player knows nothing about what the old one did.
        call = await until_finished(calls, updates, fast)
        assert [(line.speaker, line.text) for line in call.transcript] == SAMPLE_CALLS[SUNITA]

    run(fast, scenario)


def test_hanging_up_in_the_middle_of_a_line(
    fast: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario(calls: CallService, updates: LiveUpdates) -> None:
        hear, first = calls.hear, await answered_call(calls)

        async def hang_up_during_line_3(call_id: UUID, speaker: Speaker, text: str) -> Call:
            if call_id == first.id and text == SAMPLE_CALLS[SUNITA][2].text:
                assert len((await calls.end(call_id)).transcript) == 2
                await skip_summaries()
                await answered_call(calls)  # and she calls again at once
            return await hear(call_id, speaker, text)

        monkeypatch.setattr(calls, "hear", hang_up_during_line_3)
        # The second call is played from its beginning. Nothing of the first one leaks into it.
        second = await until_finished(calls, updates, fast)
        assert second.id != first.id
        assert [(line.speaker, line.text) for line in second.transcript] == SAMPLE_CALLS[SUNITA]

    run(fast, scenario)


def test_survives_losing_the_database(fast: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(player, "RETRY_SECONDS", 0)

    async def scenario(calls: CallService, updates: LiveUpdates) -> None:
        hear, attempts = calls.hear, 0

        async def sometimes_broken(call_id: UUID, speaker: Speaker, text: str) -> Call:
            nonlocal attempts
            attempts += 1
            if attempts % 3 == 0:
                raise ConnectionRefusedError
            return await hear(call_id, speaker, text)

        monkeypatch.setattr(calls, "hear", sometimes_broken)
        await answered_call(calls)
        call = await until_finished(calls, updates, fast)
        assert [(line.speaker, line.text) for line in call.transcript] == SAMPLE_CALLS[SUNITA]
        assert attempts > len(SAMPLE_CALLS[SUNITA])

    run(fast, scenario)


def test_nobody_is_played_outside_the_sandbox(client: TestClient, fast: Settings) -> None:
    # An answered call in which nothing was said yet: `client` talks far too slowly.
    client.post(f"/api/calls/{ring(client, SUNITA)['id']}/answer")

    def lines_after_a_moment(settings: Settings) -> int:
        with TestClient(create_app(settings), cookies=client.cookies) as backend:
            count_lines(backend)  # opening the page is what starts the player
            time.sleep(0.5)
            return count_lines(backend)

    assert lines_after_a_moment(fast.model_copy(update={"environment": "production"})) == 0
    # The same call and the same wait in the sandbox, to show that the wait was long enough.
    assert lines_after_a_moment(fast) > 0


def count_lines(client: TestClient) -> int:
    with client.websocket_connect(LIVE) as screen:
        return len(screen.receive_json()["transcript"])


def test_every_sample_caller_has_a_conversation() -> None:
    callers = {phone.standard(caller.phone, "IN") for caller in SAMPLE_CALLERS}
    assert callers == set(SAMPLE_CALLS)
    for conversation in SAMPLE_CALLS.values():
        assert {line.speaker for line in conversation} == set(Speaker)
        assert all(line.text for line in conversation)


def test_a_misspelled_speaker_is_noticed() -> None:
    with pytest.raises(ValueError, match="custmer"):
        script("Custmer: Hello?")
