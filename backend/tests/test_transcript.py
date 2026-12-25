"""What is said during a call: saved in order, sent to the screen, and kept private."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select

from call_copilot.calls.service import CallService
from call_copilot.calls.tables import CallRow, LineRow, Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.config import Settings
from call_copilot.errors import ConflictError, NotFoundError
from call_copilot.people.tables import TEAM
from call_copilot.sandbox.directory import SandboxDirectory
from tests.conftest import (
    TESTER,
    add_tester,
    forget_calls,
    open_database,
    skip_summaries,
    the_company,
)

SUNITA = "9000000001"


@asynccontextmanager
async def call_service(settings: Settings) -> AsyncIterator[tuple[CallService, LiveUpdates]]:
    """The call service on its own, without the web part, and with no calls in it yet."""
    async with open_database() as database:
        await forget_calls(database)
        await add_tester(database)
        updates = LiveUpdates()
        yield (
            CallService(
                TESTER,
                database,
                SandboxDirectory(database, TEAM),
                the_company(database),
                updates,
                settings,
            ),
            updates,
        )


def run(
    settings: Settings, scenario: Callable[[CallService, LiveUpdates], Awaitable[None]]
) -> None:
    async def start() -> None:
        async with asyncio.timeout(20), call_service(settings) as (calls, updates):
            await scenario(calls, updates)

    asyncio.run(start())


async def answered_call(calls: CallService) -> Call:
    return await calls.answer((await calls.ring(SUNITA)).id)


def test_lines_are_kept_in_the_order_they_were_said(settings: Settings) -> None:
    async def scenario(calls: CallService, _: LiveUpdates) -> None:
        call = await answered_call(calls)
        assert call.transcript == []
        await calls.hear(call.id, Speaker.SUPPORT, "Namaste")
        await calls.hear(call.id, Speaker.CUSTOMER, "Hello, order nahi aaya")

        # `current` reads the database again, so this is also what a refreshed page gets.
        current = await calls.current()
        assert current is not None
        assert [(line.number, line.speaker, line.text) for line in current.transcript] == [
            (1, Speaker.SUPPORT, "Namaste"),
            (2, Speaker.CUSTOMER, "Hello, order nahi aaya"),
        ]
        ended = await calls.end(call.id)
        assert len(ended.transcript) == 2  # still there to read after hanging up
        await skip_summaries()
        assert (await calls.ring(SUNITA)).transcript == []  # and the next call starts empty

    run(settings, scenario)


def test_two_people_finishing_together_get_different_numbers(settings: Settings) -> None:
    async def scenario(calls: CallService, _: LiveUpdates) -> None:
        call = await answered_call(calls)
        said = [f"line {i}" for i in range(12)]
        await asyncio.gather(*(calls.hear(call.id, Speaker.CUSTOMER, text) for text in said))

        current = await calls.current()
        assert current is not None
        assert [line.number for line in current.transcript] == list(range(1, 13))
        assert sorted(line.text for line in current.transcript) == sorted(said)  # none lost

    run(settings, scenario)


def test_a_slow_screen_misses_nothing(settings: Settings) -> None:
    async def scenario(calls: CallService, updates: LiveUpdates) -> None:
        with updates.subscribe() as slow_screen:
            call = await answered_call(calls)
            for text in ("one", "two", "three"):
                await calls.hear(call.id, Speaker.CUSTOMER, text)
            # It never read anything until now, yet one message brings it fully up to date.
            newest = await slow_screen.get()
            assert [line.text for line in newest.transcript] == ["one", "two", "three"]
            assert slow_screen.empty()

    run(settings, scenario)


def test_nothing_is_heard_outside_the_call(settings: Settings) -> None:
    async def scenario(calls: CallService, _: LiveUpdates) -> None:
        call = await calls.ring(SUNITA)
        with pytest.raises(ConflictError, match="before the call is answered"):
            await calls.hear(call.id, Speaker.CUSTOMER, "Hello?")
        await calls.answer(call.id)
        await calls.end(call.id)
        with pytest.raises(ConflictError, match="already ended"):
            await calls.hear(call.id, Speaker.CUSTOMER, "Hello?")
        with pytest.raises(NotFoundError):
            await calls.hear(uuid4(), Speaker.CUSTOMER, "Hello?")

    run(settings, scenario)


def test_deleting_a_call_deletes_what_was_said(settings: Settings) -> None:
    async def scenario(calls: CallService, _: LiveUpdates) -> None:
        call = await answered_call(calls)
        await calls.hear(call.id, Speaker.CUSTOMER, "Something private")
        async with open_database() as database, database.begin() as session:
            await session.execute(delete(CallRow).where(CallRow.id == call.id))
            assert await session.scalar(select(func.count()).select_from(LineRow)) == 0

    run(settings, scenario)


def test_what_people_say_never_reaches_the_log(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG", logger="call_copilot")

    async def scenario(calls: CallService, _: LiveUpdates) -> None:
        call = await answered_call(calls)
        await calls.hear(call.id, Speaker.CUSTOMER, "Mera PIN 4321 hai")
        assert str(call.id) in caplog.text
        assert "4321" not in caplog.text

    run(settings, scenario)
