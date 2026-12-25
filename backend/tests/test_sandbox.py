"""The made-up company: its tables, its demo customers, and what the copilot may see of them."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date, timedelta

import pytest
from alembic import command

from call_copilot.__main__ import reset
from call_copilot.config import Settings
from call_copilot.database import alembic_config, is_up_to_date
from call_copilot.directory import CustomerDirectory, RequestStatus
from call_copilot.people.tables import TEAM
from call_copilot.sandbox.directory import SandboxDirectory
from tests.conftest import open_database


def ask[Answer](question: Callable[[CustomerDirectory], Awaitable[Answer]]) -> Answer:
    """Ask the directory one question and return the answer."""

    async def run() -> Answer:
        async with open_database() as database:
            return await question(SandboxDirectory(database, TEAM))

    return asyncio.run(run())


def test_the_tables_match_the_classes(settings: Settings) -> None:
    """Fails when a table class was changed without adding a migration."""
    assert is_up_to_date(settings.database_url)
    command.check(alembic_config(settings.database_url))


def test_requests_keep_their_order_when_the_tables_change(settings: Settings) -> None:
    """Migration 0005 replaced a link to the order by the order's number. Go back, and forth."""
    config = alembic_config(settings.database_url)
    try:
        command.downgrade(config, "0004")
    finally:
        command.upgrade(config, "head")
    customer = ask(lambda d: d.get(4))
    assert customer is not None
    assert [r.order_number for r in customer.requests] == ["HA0612", None]


def test_finds_everyone_who_shares_a_number(settings: Settings) -> None:
    assert [c.name for c in ask(lambda d: d.find_by_phone("+919000000001"))] == ["Sunita Rao"]
    assert [c.name for c in ask(lambda d: d.find_by_phone("+919000000005"))] == [
        "Anil Mehta",
        "Rekha Mehta",
    ]
    assert ask(lambda d: d.find_by_phone("+919000000099")) == []


@pytest.mark.parametrize("as_spoken", ["HA1002", "ha 1002", "HA-10 02"])
def test_finds_a_customer_by_order_number_however_it_is_typed(
    settings: Settings, as_spoken: str
) -> None:
    match = ask(lambda d: d.find_by_order_number(as_spoken))
    assert match is not None
    assert match.name == "Imran Qureshi"


def test_a_customer_comes_with_their_history_newest_first(settings: Settings, today: date) -> None:
    customer = ask(lambda d: d.get(1))
    assert customer is not None
    assert [o.number for o in customer.orders] == ["HA1001", "HA0874"]
    assert customer.orders[0].items[0].title == "Mixer grinder 750 W"
    assert [c.happened_on for c in customer.contacts] == [
        today - timedelta(days=1),
        today - timedelta(days=3),
    ]


def test_a_request_knows_its_order(settings: Settings) -> None:
    customer = ask(lambda d: d.get(4))
    assert customer is not None
    assert [(r.status, r.order_number) for r in customer.requests] == [
        (RequestStatus.OPEN, "HA0612"),
        (RequestStatus.CLOSED, None),
    ]


def test_private_details_stay_behind_the_boundary(settings: Settings) -> None:
    customer = ask(lambda d: d.get(1))
    assert customer is not None
    everything_sent = customer.model_dump_json()
    assert customer.email_hint == "s•••@example.com"
    assert "sunita@" not in everything_sent
    assert "Sample Lane" not in everything_sent


def test_unknown_customer(settings: Settings) -> None:
    assert ask(lambda d: d.get(999)) is None


def test_reset_refuses_outside_the_sandbox(settings: Settings) -> None:
    with pytest.raises(SystemExit, match="Refused"):
        reset(settings.model_copy(update={"environment": "production"}))
    assert ask(lambda d: d.get(1)) is not None
