"""The summary after a call: what the person can do, what the AI may do, and what gets saved."""

import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from call_copilot.calls.service import CallService
from call_copilot.calls.tables import Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.config import Settings
from call_copilot.directory import Contact
from call_copilot.errors import ConflictError
from call_copilot.forms.checks import Change
from call_copilot.people.tables import TEAM
from call_copilot.sandbox.directory import SandboxDirectory
from call_copilot.wrapup.service import SummaryService
from tests.conftest import TESTER, forget_calls, open_database, the_company
from tests.test_calls import ring
from tests.test_live import LIVE

SUNITA, MEHTAS = "9000000001", "9000000005"
DONE = {"summary": "Her mixer is late.", "outcome": "follow_up", "promise": "Call the courier"}


def hung_up(client: TestClient, settings: Settings, phone: str) -> str:
    """A call in which the customer said something, and which has ended. Returns its address."""
    call = ring(client, phone)
    address = f"/api/calls/{call['id']}"
    client.post(f"{address}/answer")

    async def talk() -> None:
        async with open_database() as database:
            calls = CallService(
                TESTER,
                database,
                SandboxDirectory(database, TEAM),
                the_company(database),
                LiveUpdates(),
                settings,
            )
            await calls.hear(call["id"], Speaker.CUSTOMER, "Mixer abhi tak nahi aaya")

    asyncio.run(talk())
    assert client.post(f"{address}/end").json()["summary"]["status"] == "open"
    return address


def save(client: TestClient, call: str, values: dict[str, str]) -> Any:
    return client.post(f"{call}/summary/save", json={"values": values})


def test_a_saved_summary_becomes_earlier_contact_and_a_reason_next_time(
    client: TestClient, settings: Settings, today: date
) -> None:
    call = hung_up(client, settings, SUNITA)
    tomorrow = (today + timedelta(days=1)).isoformat()
    saved = save(client, call, {**DONE, "promise_on": tomorrow}).json()
    assert saved["summary"]["status"] == "saved"
    contact = saved["customer"]["contacts"][0]
    assert contact.pop("id")
    assert contact == {
        **DONE,
        "channel": "Phone",
        "happened_on": str(today),
        "promise_on": tomorrow,
        "promise_kept_on": None,
    }

    again = ring(client, SUNITA)
    reason = {"urgency": "open", "title": "Our promise is due tomorrow", "detail": DONE["promise"]}
    assert reason in again["likely_reasons"]


def test_no_summary_without_a_customer_who_spoke(client: TestClient) -> None:
    missed = ring(client, SUNITA)["id"]
    assert client.post(f"/api/calls/{missed}/end").json()["summary"] is None
    silent = ring(client, SUNITA)["id"]
    client.post(f"/api/calls/{silent}/answer")
    assert client.post(f"/api/calls/{silent}/end").json()["summary"] is None
    assert client.post(f"/api/calls/{silent}/summary/skip").status_code == 409


def test_the_next_call_waits_until_the_summary_is_done(
    client: TestClient, settings: Settings
) -> None:
    call = hung_up(client, settings, SUNITA)
    with client.websocket_connect(LIVE) as refreshed:
        assert refreshed.receive_json()["summary"]["status"] == "open"
    refused = client.post("/api/sandbox/calls", json={"phone": SUNITA})
    assert (refused.status_code, "save or skip" in refused.json()["detail"]) == (409, True)

    skipped = client.post(f"{call}/summary/skip").json()
    assert skipped["summary"]["status"] == "skipped"
    assert len(skipped["customer"]["contacts"]) == 2  # as before
    with client.websocket_connect(LIVE) as refreshed:
        assert refreshed.receive_json() is None
    ring(client, SUNITA)


def test_a_double_click_saves_one_summary(client: TestClient, settings: Settings) -> None:
    call = hung_up(client, settings, SUNITA)
    with ThreadPoolExecutor() as pool:
        codes = list(pool.map(lambda _: save(client, call, DONE).status_code, range(3)))
    assert sorted(codes) == [200, 409, 409]
    assert len(ring(client, SUNITA)["customer"]["contacts"]) == 3


def test_the_company_keeps_one_contact_per_call(settings: Settings, today: date) -> None:
    """If we crash after saving there and before saving here, the person clicks again."""
    contact = Contact(
        channel="Phone", summary="Hi", happened_on=today, outcome="solved", promise=None
    )

    async def twice() -> int:
        async with open_database() as database:
            await forget_calls(database)
            directory, call_id = SandboxDirectory(database, TEAM), uuid4()
            for _ in range(2):
                await directory.log_contact(1, contact, call_id)
            customer = await directory.get(1)
            await forget_calls(database)
            assert customer
            return sum(c.summary == "Hi" for c in customer.contacts)

    assert asyncio.run(twice()) == 1


def test_what_can_not_be_saved(client: TestClient, settings: Settings, today: date) -> None:
    call = hung_up(client, settings, SUNITA)

    def refusal(values: dict[str, str]) -> str:
        reply = save(client, call, values)
        assert reply.status_code == 422
        return str(reply.json()["detail"])

    assert refusal({}) == "Still needed: Summary, Outcome."
    assert refusal({**DONE, "outcome": "great"}) == "Outcome: pick one from the list."
    assert refusal({**DONE, "promise_on": "2020-01-01"}).startswith("By when: pick a day")
    assert "what we promised" in refusal({**DONE, "promise": "", "promise_on": str(today)})
    wrong = client.post(f"{call}/summary/field", json={"name": "topic", "value": "x"})
    assert wrong.status_code == 409


def test_an_unknown_customer_is_picked_first(client: TestClient, settings: Settings) -> None:
    call = hung_up(client, settings, MEHTAS)
    refused = save(client, call, DONE)
    assert (refused.status_code, "Pick the customer" in refused.json()["detail"]) == (409, True)
    people = ring_people(client)
    client.post(f"{call}/customer", json={"customer_id": people[1]})
    saved = save(client, call, DONE).json()
    assert saved["customer"]["name"] == "Rekha Mehta"
    assert saved["customer"]["contacts"][0]["summary"] == DONE["summary"]


def ring_people(client: TestClient) -> list[int]:
    with client.websocket_connect(LIVE) as screen:
        return [person["id"] for person in screen.receive_json()["same_number"]]


# ---------- The AI ----------


Scenario = Callable[[CallService, SummaryService, Call], Awaitable[None]]


def after_a_call(settings: Settings, scenario: Scenario) -> None:
    async def start() -> None:
        async with open_database() as database:
            await forget_calls(database)
            directory = SandboxDirectory(database, TEAM)
            calls = CallService(
                TESTER, database, directory, the_company(database), LiveUpdates(), settings
            )
            summaries = SummaryService(database, calls, directory, the_company(database), settings)
            call = await calls.answer((await calls.ring(SUNITA)).id)
            await calls.hear(call.id, Speaker.CUSTOMER, "Kal bhej denge na?")
            await calls.hear(call.id, Speaker.SUPPORT, "Hum courier se baat karke batate hain.")
            await scenario(calls, summaries, await calls.end(call.id))

    asyncio.run(start())


def change(field: str, quote: str, value: str) -> Change:
    return Change(field=field, quote=quote, value=value)


async def fields(calls: CallService) -> dict[str, str]:
    call = await calls.current()
    assert call
    assert call.summary
    return {field.name: field.value for field in call.summary.fields if field.value}


def test_a_promise_needs_the_support_persons_words(settings: Settings, today: date) -> None:
    async def scenario(calls: CallService, summaries: SummaryService, call: Call) -> None:
        tomorrow = (today + timedelta(days=1)).isoformat()
        wish = [
            change("summary", "", "Her order is late."),
            change("outcome", "nobody said this", "solved"),
            change("promise", "Kal bhej denge na?", "Send it tomorrow"),
            change("promise_on", "Kal bhej denge na?", tomorrow),
        ]
        await summaries.write(call.id, wish)
        # The customer asked, but we never said yes. And without a promise there is no day.
        assert await fields(calls) == {"summary": "Her order is late."}

        said = "courier se baat karke"
        promised = [change("outcome", said, "solved"), change("promise", said, "Call her")]
        await summaries.write(call.id, promised)
        now = await fields(calls)
        # It can't be solved while we still have to do something.
        assert (now["promise"], now["outcome"]) == ("Call her", "follow_up")

    after_a_call(settings, scenario)


def test_what_the_person_wrote_stays(settings: Settings) -> None:
    async def scenario(calls: CallService, summaries: SummaryService, call: Call) -> None:
        await summaries.edit(call.id, "summary", "My own words")
        await summaries.edit(call.id, "outcome", None)
        said = "Hum courier se baat"
        await summaries.write(
            call.id,
            [
                change("summary", "", "The AI's words"),
                change("outcome", said, "follow_up"),
                change("promise", said, "Ask the courier"),
            ],
        )
        assert await fields(calls) == {"summary": "My own words", "promise": "Ask the courier"}

        # The screen decides what is saved, also if the AI changed something a moment ago.
        saved = await summaries.save(call.id, {"summary": "Mine", "outcome": "solved"})
        assert saved.customer
        newest = saved.customer.contacts[0]
        assert (newest.summary, newest.outcome) == ("Mine", "solved")
        assert newest.promise is None
        with pytest.raises(ConflictError):
            await summaries.write(call.id, [change("summary", "", "Too late")])

    after_a_call(settings, scenario)
