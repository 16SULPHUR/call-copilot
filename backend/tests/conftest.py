"""Shared setup for the tests. pytest hands these to any test that names them as an argument."""

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, update

from call_copilot.app import create_app
from call_copilot.calls.tables import CallRow
from call_copilot.config import Settings
from call_copilot.database import Database, migrate
from call_copilot.sandbox import demo_data
from call_copilot.sandbox.tables import ContactRow, RequestRow
from call_copilot.wrapup.tables import SummaryRow, SummaryStatus

# Tests run on real PostgreSQL, in a database of their own, so they catch what a fake would miss.
TEST_DATABASE_URL = os.environ.get(
    "COPILOT_TEST_DATABASE_URL",
    "postgresql+asyncpg://call_copilot:call_copilot@127.0.0.1:5433/call_copilot_test",
)
# The tests empty every table first. This stops them from ever doing that to another database.
assert TEST_DATABASE_URL.endswith("_test"), "The test database's name must end in _test"


@asynccontextmanager
async def open_database() -> AsyncIterator[Database]:
    database = Database(TEST_DATABASE_URL)
    try:
        yield database
    finally:
        await database.close()


async def forget_calls(database: Database) -> None:
    """Delete every call, and what was filed by approving a form or saving a summary."""
    async with database.begin() as session:
        await session.execute(delete(CallRow))
        for table in (RequestRow, ContactRow):
            await session.execute(delete(table).where(table.submission.is_not(None)))


async def skip_summaries() -> None:
    """For tests about something else, that need a second call after one with a conversation."""
    async with open_database() as database, database.begin() as session:
        await session.execute(update(SummaryRow).values(status=SummaryStatus.SKIPPED))


@pytest.fixture(scope="session")
def demo_customers() -> None:
    """Create the tables and demo customers once, for all tests together.

    Tests only add requests and calls to them, and `forget_calls` takes those away again.
    """
    migrate(TEST_DATABASE_URL)

    async def rebuild() -> None:
        async with open_database() as database:
            await demo_data.rebuild(database, Settings().today())

    asyncio.run(rebuild())


@pytest.fixture
def settings(demo_customers: None) -> Settings:
    # _env_file=None: your own .env must not change what the tests do.
    # The sample callers talk so slowly here that they never finish a word. Otherwise a line could
    # appear in the middle of a test about something else. test_player.py speeds them up.
    # ai_pause=0: a stand-in for the AI has no limit, so there is nothing to wait for.
    return Settings(
        _env_file=None,  # type: ignore[call-arg]  # known to pydantic, but not to mypy
        database_url=TEST_DATABASE_URL,
        play_speed=0.0001,
        gemini_api_key=None,
        ai_pause=0,
    )


@pytest.fixture
def today(settings: Settings) -> date:
    return settings.today()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """The whole backend, called directly without a network, with no calls in it yet."""

    async def clean() -> None:
        async with open_database() as database:
            await forget_calls(database)

    asyncio.run(clean())
    with TestClient(create_app(settings)) as client:
        yield client
