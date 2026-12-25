"""Forms: what the person can do, what the AI may do, and who wins when they disagree."""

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
from call_copilot.directory import NewRequest
from call_copilot.errors import ConflictError
from call_copilot.forms.checks import Change, Suggestion
from call_copilot.forms.service import FormService
from call_copilot.forms.tables import DraftStatus, Source
from call_copilot.people.tables import TEAM
from call_copilot.sandbox.directory import SandboxDirectory
from tests.conftest import TESTER, forget_calls, open_database, skip_summaries, the_company
from tests.test_calls import ring
from tests.test_live import LIVE

SUNITA, HARPREET, MEHTAS = "9000000001", "9000000004", "9000000005"
MIXER = "HA1001 Mixer grinder 750 W"
COMPLAINT = {"topic": "late_delivery", "wish": "Deliver it before Sunday", "product": MIXER}


def answered(client: TestClient, phone: str) -> str:
    """Ring and answer. Returns the address of the call."""
    address = f"/api/calls/{ring(client, phone)['id']}"
    client.post(f"{address}/answer")
    return address


def values(call: dict[str, Any]) -> dict[str, str]:
    return {f["name"]: f["value"] for f in call["draft"]["fields"] if f["value"]}


# ---------- The person ----------


def test_a_form_filled_in_by_hand_becomes_a_real_request(client: TestClient, today: date) -> None:
    call = answered(client, SUNITA)
    opened = client.post(f"{call}/form", json={"kind": "complaint"}).json()["draft"]
    assert (opened["status"], opened["chosen_by"]) == ("open", "person")
    assert {"value": MIXER, "label": "Mixer grinder 750 W · HA1001"} in opened["fields"][1][
        "options"
    ]

    edited = client.post(f"{call}/form/field", json={"name": "topic", "value": "late_delivery"})
    assert values(edited.json()) == {"topic": "late_delivery"}

    tomorrow = (today + timedelta(days=1)).isoformat()
    filled = {**COMPLAINT, "call_on": tomorrow, "call_from": "17:00", "notes": "Asked twice."}
    done = client.post(f"{call}/form/approve", json={"kind": "complaint", "values": filled}).json()
    assert done["draft"]["status"] == "approved"
    request = done["customer"]["requests"][0]
    assert request["reference"] == done["draft"]["reference"]
    assert request["subject"] == "Complaint: Late delivery"
    assert (request["order_number"], request["due_on"]) == ("HA1001", tomorrow)
    assert request["notes"].startswith("Topic: Late delivery · Customer wants: Deliver it before")
    assert request["notes"].endswith("Call back from: 17:00 · Asked twice.")


def test_a_double_click_files_one_request(client: TestClient) -> None:
    call = answered(client, SUNITA)
    client.post(f"{call}/form", json={"kind": "complaint"})

    def approve(_: int) -> int:
        form = {"kind": "complaint", "values": COMPLAINT}
        return client.post(f"{call}/form/approve", json=form).status_code

    with ThreadPoolExecutor() as pool:
        assert sorted(pool.map(approve, range(3))) == [200, 409, 409]
    assert len(client.post(f"{call}/end").json()["customer"]["requests"]) == 1


def test_an_incomplete_or_wrong_form_is_not_filed(client: TestClient) -> None:
    call = answered(client, SUNITA)
    client.post(f"{call}/form", json={"kind": "return"})

    def refusal(values: dict[str, str]) -> str:
        reply = client.post(f"{call}/form/approve", json={"kind": "return", "values": values})
        assert reply.status_code == 422
        text: str = reply.json()["detail"]
        return text

    assert refusal({}) == "Still needed: Product, Reason, Customer wants."
    complete = {"product": MIXER, "return_reason": "other", "solution": "refund"}
    assert (
        refusal({**complete, "product": "HA0990 Steam iron"}) == "Product: pick one from the list."
    )
    assert refusal({**complete, "call_on": "2020-01-01"}).startswith("Call back on: pick a day")
    current = client.post(f"{call}/end").json()
    assert (current["draft"]["status"], current["customer"]["requests"]) == ("open", [])


def test_an_unfinished_form_survives_hanging_up_and_blocks_the_next_call(
    client: TestClient,
) -> None:
    call = answered(client, SUNITA)
    client.post(f"{call}/form", json={"kind": "complaint"})
    client.post(f"{call}/end")
    with client.websocket_connect(LIVE) as refreshed:
        assert refreshed.receive_json()["draft"]["status"] == "open"
    refused = client.post("/api/sandbox/calls", json={"phone": SUNITA})
    assert (refused.status_code, "approve or discard" in refused.json()["detail"]) == (409, True)

    assert client.post(f"{call}/form/discard").json()["draft"]["status"] == "discarded"
    with client.websocket_connect(LIVE) as refreshed:
        assert refreshed.receive_json() is None
    ring(client, SUNITA)
    late = client.post(f"{call}/form", json={"kind": "complaint"})
    assert "Another call has come in" in late.json()["detail"]


def test_the_customer_can_be_picked_after_hanging_up(client: TestClient) -> None:
    call = answered(client, MEHTAS)
    client.post(f"{call}/form", json={"kind": "callback"})
    form = {"kind": "callback", "values": {"reason": "Bill", "call_on": str(date.max)}}
    people = client.post(f"{call}/end").json()["same_number"]
    assert "Pick the customer first" in client.post(f"{call}/form/approve", json=form).text
    picked = client.post(f"{call}/customer", json={"customer_id": people[1]["id"]}).json()
    assert picked["customer"]["name"] == "Rekha Mehta"


def test_another_customer_means_another_product(client: TestClient) -> None:
    call = answered(client, SUNITA)
    client.post(f"{call}/form", json={"kind": "complaint"})
    client.post(f"{call}/form/field", json={"name": "product", "value": MIXER})
    client.post(f"{call}/form/field", json={"name": "wish", "value": "Refund"})
    changed = client.post(f"{call}/order", json={"order_number": "HA1002"}).json()
    assert values(changed) == {"wish": "Refund"}
    assert [o["value"] for o in changed["draft"]["fields"][1]["options"]] == [
        "HA1002 Electric kettle 1.5 L"
    ]


def test_facts_about_the_product_are_looked_up(client: TestClient) -> None:
    call = answered(client, HARPREET)
    client.post(f"{call}/form", json={"kind": "repair"})
    fan = {"name": "product", "value": "HA0612 Ceiling fan 1200 mm"}
    remarks = client.post(f"{call}/form/field", json=fan).json()["draft"]["remarks"]
    assert remarks[0].startswith("Warranty until")
    assert remarks[1] == "RQ2002 is already open for this order: Repair visit for ceiling fan."


def test_there_is_no_form_without_a_conversation(client: TestClient) -> None:
    address = f"/api/calls/{ring(client, SUNITA)['id']}"
    assert client.post(f"{address}/form", json={"kind": "complaint"}).status_code == 409
    client.post(f"{address}/answer")
    for step in ("approve", "discard", "field"):
        body = {"kind": "complaint", "values": {}, "name": "topic", "value": None}
        assert client.post(f"{address}/form/{step}", json=body).status_code == 409


def test_the_company_never_files_the_same_form_twice(settings: Settings, today: date) -> None:
    """As if the backend crashed after filing, and the person clicked again."""

    async def scenario() -> None:
        async with open_database() as database:
            await forget_calls(database)
            directory, form = SandboxDirectory(database, TEAM), uuid4()
            request = NewRequest(
                kind="callback",
                order_number=None,
                subject="Call back",
                notes="",
                opened_on=today,
                due_on=None,
            )
            first = await directory.file_request(1, request, form)
            assert await directory.file_request(1, request, form) == first
            assert await directory.file_request(1, request, uuid4()) != first

    asyncio.run(scenario())


# ---------- The AI ----------


def suggest(form: str | None, **changes: tuple[str, str | None]) -> Suggestion:
    """suggest(kind, topic=("the quote", "the value"))"""
    proposed = [Change(field=f, quote=quote, value=value) for f, (quote, value) in changes.items()]
    return Suggestion(form=form, changes=proposed)


def with_ai(
    settings: Settings, scenario: Callable[[CallService, FormService, Call], Awaitable[None]]
) -> None:
    """Runs the scenario in a call where Sunita has already said a few things."""

    async def start() -> None:
        async with asyncio.timeout(20), open_database() as database:
            await forget_calls(database)
            directory = SandboxDirectory(database, TEAM)
            calls = CallService(
                TESTER, database, directory, the_company(database), LiveUpdates(), settings
            )
            call = await calls.answer((await calls.ring(SUNITA)).id)
            for text in ("Mixer abhi tak nahi aaya", "Refund nahi, bas jaldi bhej dijiye"):
                await calls.hear(call.id, Speaker.CUSTOMER, text)
            await scenario(
                calls,
                FormService(database, calls, directory, the_company(database), settings),
                call,
            )

    asyncio.run(start())


async def filled(calls: CallService) -> dict[str, tuple[str | None, Source]]:
    call = await calls.current()
    assert call is not None
    assert call.draft is not None
    return {f.name: (f.value, f.source) for f in call.draft.fields if f.source}


LATE = suggest("complaint", topic=("abhi tak nahi aaya", "late_delivery"))


def test_the_ai_opens_a_form_and_shows_its_evidence(settings: Settings) -> None:
    async def scenario(calls: CallService, forms: FormService, call: Call) -> None:
        nothing_yet = suggest(None)
        without_evidence = suggest("repair", work=("nobody said this", "repair"))
        for answer in (nothing_yet, without_evidence):
            await forms.suggest(call.id, answer)
            current = await calls.current()
            assert current is not None
            assert current.draft is None

        await forms.suggest(call.id, LATE)
        current = await calls.current()
        assert current is not None
        assert current.draft is not None
        assert (current.draft.kind, current.draft.chosen_by) == ("complaint", Source.AI)
        topic = current.draft.fields[0]
        assert (topic.value, topic.source) == ("late_delivery", Source.AI)
        assert (topic.quote, topic.line) == ("abhi tak nahi aaya", 1)

    with_ai(settings, scenario)


def test_the_persons_edit_wins(settings: Settings) -> None:
    async def scenario(calls: CallService, forms: FormService, call: Call) -> None:
        await forms.suggest(call.id, LATE)
        await forms.edit(call.id, "topic", "service")
        await forms.edit(call.id, "notes", None)  # emptied on purpose
        await forms.suggest(
            call.id,
            suggest(
                "return",  # and it would like another form, too
                topic=("nahi aaya", "late_delivery"),
                notes=("jaldi bhej dijiye", "In a hurry"),
                wish=("jaldi bhej dijiye", "Fast delivery"),
            ),
        )
        assert await filled(calls) == {
            "topic": ("service", Source.PERSON),
            "notes": (None, Source.PERSON),
            "wish": ("Fast delivery", Source.AI),
        }

    with_ai(settings, scenario)


def test_the_ai_may_change_its_mind_until_a_person_takes_over(settings: Settings) -> None:
    async def scenario(calls: CallService, forms: FormService, call: Call) -> None:
        await forms.suggest(
            call.id,
            suggest(LATE.form, topic=("nahi aaya", "late_delivery"), product=("Mixer", MIXER)),
        )
        await forms.suggest(call.id, suggest("return", solution=("Refund", "refund")))
        # The product fits both forms, so it stays. The topic doesn't.
        assert await filled(calls) == {
            "product": (MIXER, Source.AI),
            "solution": ("refund", Source.AI),
        }
        taken_back = suggest("return", solution=("Refund nahi", None))
        await forms.suggest(call.id, taken_back)
        assert await filled(calls) == {"product": (MIXER, Source.AI)}

    with_ai(settings, scenario)


def test_a_call_back_never_replaces_a_form_that_already_fits(settings: Settings) -> None:
    async def scenario(calls: CallService, forms: FormService, call: Call) -> None:
        await forms.suggest(call.id, LATE)
        await forms.suggest(
            call.id,
            suggest(
                "callback",
                reason=("jaldi bhej dijiye", "Wants to know more"),
                notes=("Refund nahi", "Doesn't want a refund"),
            ),
        )
        # The form stays a complaint. What fits into it is still welcome.
        assert await filled(calls) == {
            "topic": ("late_delivery", Source.AI),
            "notes": ("Doesn't want a refund", Source.AI),
        }

    with_ai(settings, scenario)


def test_what_was_on_the_screen_is_what_gets_saved(settings: Settings) -> None:
    async def scenario(calls: CallService, forms: FormService, call: Call) -> None:
        await forms.suggest(call.id, LATE)
        # The person sees "late_delivery" and clicks. Just before that, the AI changes its mind.
        await forms.suggest(call.id, suggest(LATE.form, topic=("nahi aaya", "other")))
        done = await forms.approve(call.id, "complaint", COMPLAINT)
        assert done.customer is not None
        assert done.customer.requests[0].subject == "Complaint: Late delivery"

    with_ai(settings, scenario)


@pytest.mark.parametrize("finish", ["approve", "discard"])
def test_a_finished_form_stays_finished(settings: Settings, finish: str) -> None:
    async def scenario(calls: CallService, forms: FormService, call: Call) -> None:
        await forms.suggest(call.id, LATE)
        if finish == "approve":
            await forms.approve(call.id, "complaint", COMPLAINT)
        else:
            await forms.discard(call.id)
        await forms.suggest(call.id, suggest("return", notes=("Refund", "Refund?")))
        ended = await calls.end(call.id)
        assert ended.draft is not None
        assert ended.draft.status is not DraftStatus.OPEN

        # The person can still start another one.
        another = await forms.choose(call.id, "callback")
        assert another.draft is not None
        assert another.draft.id != ended.draft.id

    with_ai(settings, scenario)


def test_an_answer_that_comes_after_the_next_call_is_ignored(settings: Settings) -> None:
    async def scenario(calls: CallService, forms: FormService, call: Call) -> None:
        await calls.end(call.id)
        await skip_summaries()
        newer = await calls.ring(SUNITA)
        with pytest.raises(ConflictError):
            await forms.suggest(call.id, LATE)
        current = await calls.current()
        assert current is not None
        assert (current.id, current.draft) == (newer.id, None)

    with_ai(settings, scenario)


def test_the_log_says_what_was_dropped_but_not_what_was_said(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    async def scenario(calls: CallService, forms: FormService, call: Call) -> None:
        invented = suggest(
            LATE.form, topic=("nahi aaya", "late_delivery"), wish=("ek naya mixer", "A new mixer")
        )
        await forms.suggest(call.id, invented)

    caplog.set_level("DEBUG", logger="call_copilot")
    with_ai(settings, scenario)
    assert "AI filled topic" in caplog.text
    assert "wish: nobody said that" in caplog.text
    for private in ("nahi aaya", "mixer", "Mixer", "late_delivery", "Sunita"):
        assert private not in caplog.text
