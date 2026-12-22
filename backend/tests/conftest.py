"""Shared setup for the tests. pytest hands these to any test that names them as an argument."""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from call_copilot.app import create_app
from call_copilot.config import Settings

# Tests run on real PostgreSQL, in a database of their own, so they catch what a fake would miss.
TEST_DATABASE_URL = os.environ.get(
    "COPILOT_TEST_DATABASE_URL",
    "postgresql+asyncpg://call_copilot:call_copilot@127.0.0.1:5433/call_copilot_test",
)


@pytest.fixture
def settings() -> Settings:
    # _env_file=None: your own .env must not change what the tests do.
    return Settings(_env_file=None, database_url=TEST_DATABASE_URL)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """The whole backend, called directly without a network."""
    with TestClient(create_app(settings)) as client:
        yield client
