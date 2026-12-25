"""The help desk in HubSpot: finding a customer, filing tickets and calls, reading them back."""

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from call_copilot import memory
from call_copilot.app import create_app
from call_copilot.config import Settings
from call_copilot.directory import (
    CompanyDownError,
    Contact,
    Identity,
    NewRequest,
    RequestStatus,
)
from call_copilot.hubspot import client as client_module
from call_copilot.hubspot.client import RefusedError
from call_copilot.hubspot.fields import prepare
from call_copilot.hubspot.helpdesk import HubSpotHelpDesk
from tests.pretend_hub import PretendHub

SUNITA = Identity(
    customer_id=1, name="Sunita Rao", phone="+919000000001", email="sunita@example.com"
)
REKHA = Identity(customer_id=6, name="Rekha Mehta", phone="+919000000005", email=None)
VISIT = NewRequest(
    kind="repair",
    order_number="HA1001",
    subject="Repair visit for Mixer grinder",
    notes="Problem: Doesn't turn",
    opened_on=date(2026, 1, 15),
    due_on=date(2026, 1, 17),
)


# Runs the tests below that start with "async".
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch) -> PretendHub:
    monkeypatch.setattr(client_module, "WAIT_SECONDS", 0)
    hub = PretendHub()
    asyncio.run(prepare(hub.client()))
    hub.requests.clear()
    return hub


@pytest.fixture
def desk(hub: PretendHub) -> HubSpotHelpDesk:
    return HubSpotHelpDesk(hub.client(), Settings(_env_file=None))  # type: ignore[call-arg]


async def test_adding_our_fields_twice_does_no_harm(hub: PretendHub) -> None:
    assert await prepare(hub.client()) == 0
    hub.fields["calls"].remove("copilot_promise")
    assert await prepare(hub.client()) == 1


async def test_a_label_that_is_taken_says_what_is_wrong(
    hub: PretendHub, caplog: pytest.LogCaptureFixture
) -> None:
    field = {"name": "form", "label": "Form", "groupName": "call_copilot"}
    with pytest.raises(RefusedError, match="didn't accept this"):
        await hub.client().post("/crm/v3/properties/tickets", field)
    assert "NON_UNIQUE_PROPERTY_LABEL" in caplog.text


async def test_a_form_becomes_a_ticket_of_a_new_contact(
    hub: PretendHub, desk: HubSpotHelpDesk
) -> None:
    reference = await desk.file_request(SUNITA, VISIT, uuid4())
    contact, ticket = hub.only("contacts"), hub.only("tickets")
    assert (contact["firstname"], contact["lastname"]) == ("Sunita", "Rao")
    assert ticket["subject"] == VISIT.subject
    assert ticket["hs_pipeline_stage"] == "1"  # the first open one, in the company's own order
    (request,), _ = await desk.history(SUNITA)
    assert request.reference == reference
    assert request.model_dump(exclude={"reference", "status", "opened_on"}) == VISIT.model_dump(
        exclude={"opened_on", "extra"}
    )
    assert request.status is RequestStatus.OPEN


async def test_a_ticket_also_gets_the_companys_own_fields(
    hub: PretendHub, desk: HubSpotHelpDesk
) -> None:
    hub.describe("city_office", "City office", "enumeration", "select", pune="Pune", goa="Goa")
    hub.describe("weight", "Weight", "number", "number")
    hub.describe("hs_num_times_contacted", "Times contacted", "string", "text")
    hub.describe("hs_ticket_priority", "Priority", "enumeration", "select", HIGH="High")
    hub.describe("hubspot_owner_id", "Ticket owner", "enumeration", "select")  # no options
    fields = await desk.ticket_fields()
    assert [(field.name, field.type) for field in fields] == [
        ("city_office", "choice"),
        ("hs_ticket_priority", "choice"),
    ]
    assert fields[0].options == {"pune": "Pune", "goa": "Goa"}

    # An extra field can't replace one of ours.
    extra = {"city_office": "pune", "subject": "Something else"}
    await desk.file_request(SUNITA, VISIT.model_copy(update={"extra": extra}), uuid4())
    assert hub.only("tickets")["city_office"] == "pune"
    assert hub.only("tickets")["subject"] == VISIT.subject


async def test_a_linked_field_that_is_gone_does_not_stop_a_ticket(
    hub: PretendHub, desk: HubSpotHelpDesk, caplog: pytest.LogCaptureFixture
) -> None:
    await desk.file_request(SUNITA, VISIT.model_copy(update={"extra": {"gone": "x"}}), uuid4())
    assert hub.only("tickets")["subject"] == VISIT.subject
    assert "refused the linked fields gone" in caplog.text


async def test_nothing_is_filed_twice(hub: PretendHub, desk: HubSpotHelpDesk) -> None:
    submission = uuid4()
    hub.add("contacts", email="sunita@example.com")
    first = await desk.file_request(SUNITA, VISIT, submission)
    assert await desk.file_request(SUNITA, VISIT, submission) == first
    assert len(hub.records["tickets"]) == len(hub.records["contacts"]) == 1


@pytest.mark.parametrize("kind", ["contacts", "tickets"])
async def test_an_answer_that_got_lost(hub: PretendHub, desk: HubSpotHelpDesk, kind: str) -> None:
    """HubSpot saved it, but we never heard back. The person clicks again."""
    hub.search_is_behind = True
    hub.lose_answer_of = f"/crm/v3/objects/{kind}"
    submission = uuid4()
    with pytest.raises(CompanyDownError):
        await desk.file_request(SUNITA, VISIT, submission)
    await desk.file_request(SUNITA, VISIT, submission)
    await desk.file_request(SUNITA, VISIT, uuid4())  # the search still knows nobody
    assert len(hub.records["contacts"]) == 1
    assert len(hub.records["tickets"]) == 2


async def test_finds_somebody_the_company_knew_before(
    hub: PretendHub, desk: HubSpotHelpDesk
) -> None:
    number = hub.add("contacts", email="Sunita@Example.com".lower(), firstname="S.")
    hub.add("tickets", number, subject="Asked for a bill", hs_pipeline_stage="2")
    hub.add(
        "calls",
        number,
        hs_timestamp="2026-01-14T20:30:00Z",
        hs_call_body="<p>Wanted &amp; got a <b>bill</b></p>",
    )
    (request,), (contact,) = await desk.history(SUNITA)
    assert (request.kind, request.status) == (None, RequestStatus.IN_PROGRESS)
    assert contact.summary == "Wanted & got a bill"
    assert contact.happened_on == date(2026, 1, 15)  # two in the morning in India
    await desk.file_request(SUNITA, VISIT, uuid4())
    assert hub.only("contacts")["copilot_customer"] == "1"


async def test_a_shared_phone_is_not_enough(hub: PretendHub, desk: HubSpotHelpDesk) -> None:
    anil = hub.add("contacts", firstname="Anil", lastname="Mehta", phone="+919000000005")
    hub.add("tickets", anil, subject="Private", hs_pipeline_stage="1")
    assert await desk.history(REKHA) == ([], [])
    rekha = hub.add("contacts", firstname="Rekha", lastname="Mehta", mobilephone="+919000000005")
    hub.add("tickets", rekha, subject="Hers", hs_pipeline_stage="4")
    memory_free = HubSpotHelpDesk(hub.client(), Settings(_env_file=None))  # type: ignore[call-arg]
    (request,), _ = await memory_free.history(REKHA)
    assert (request.subject, request.status) == ("Hers", RequestStatus.CLOSED)


async def test_a_summary_becomes_a_call(hub: PretendHub, desk: HubSpotHelpDesk) -> None:
    today = datetime.now(UTC).date()
    said = Contact(
        channel="Phone",
        summary="Heard <noise> & hung up",
        happened_on=today,
        outcome="follow_up",
        promise="Call back",
        promise_on=today + timedelta(days=1),
    )
    submission = uuid4()
    await desk.log_contact(SUNITA, said, submission)
    await desk.log_contact(SUNITA, said, submission)
    assert hub.only("calls")["hs_call_body"] == "Heard &lt;noise&gt; &amp; hung up"
    _, (read,) = await desk.history(SUNITA)
    assert read.model_dump(exclude={"id", "happened_on"}) == said.model_dump(
        exclude={"id", "happened_on"}
    )

    work = await desk.open_work(today - timedelta(days=2))
    assert [(customer, contact.promise) for customer, contact in work.contacts] == [
        (1, "Call back")
    ]
    assert read.id
    assert await desk.keep_promise(read.id, today)
    _, (kept,) = await desk.history(SUNITA)
    assert kept.promise_kept_on == today
    assert await desk.keep_promise(read.id, None)
    assert not hub.only("calls")["copilot_promise_kept_on"]


async def test_ticking_off_works_before_the_search_notices(
    hub: PretendHub, desk: HubSpotHelpDesk
) -> None:
    reference = await desk.file_request(SUNITA, VISIT, uuid4())
    theirs = hub.add("tickets", subject="Not from the copilot", hs_pipeline_stage="1")
    since = date(2026, 1, 1)
    assert [r.reference for _, r in (await desk.open_work(since)).requests] == [reference]
    hub.search_is_behind = True
    assert await desk.close_request(reference, True)
    assert not (await desk.open_work(since)).requests
    (request,), _ = await desk.history(SUNITA)
    assert request.status is RequestStatus.CLOSED
    assert await desk.close_request(reference, False)
    assert len((await desk.open_work(since)).requests) == 1
    for wrong in (theirs, "99999", "../contacts/501"):
        assert not await desk.close_request(wrong, True)


async def test_remembers_for_a_minute(
    hub: PretendHub, desk: HubSpotHelpDesk, monkeypatch: pytest.MonkeyPatch
) -> None:
    await desk.history(SUNITA)
    before = len(hub.requests)
    await desk.history(SUNITA)
    assert len(hub.requests) == before
    monkeypatch.setattr(memory, "REMEMBER_SECONDS", 0)
    await desk.history(SUNITA)
    assert len(hub.requests) > before


async def test_problems(
    hub: PretendHub, desk: HubSpotHelpDesk, caplog: pytest.LogCaptureFixture
) -> None:
    hub.too_many = 2  # it just has to wait
    await desk.history(SUNITA)
    hub.down = True
    for _ in range(3):
        with pytest.raises(CompanyDownError, match="requests and earlier contact are missing"):
            await desk.history(REKHA)
    # Only the first asked HubSpot. The others didn't wait for an answer that never comes.
    assert hub.requests[-1] == "GET /crm/v3/objects/contacts/6"
    assert hub.requests.count("GET /crm/v3/objects/contacts/6") == 1
    hub.down, hub.key_is_good = False, False
    with pytest.raises(CompanyDownError, match="refuses our key"), caplog.at_level(logging.INFO):
        await desk.file_request(REKHA, VISIT, uuid4())
    assert "90000" not in caplog.text


def test_a_whole_call_with_hubspot(
    hub: PretendHub, settings: Settings, cookies: dict[str, str]
) -> None:
    with TestClient(create_app(settings, hub=hub.client()), cookies=cookies) as client:
        call = client.post("/api/sandbox/calls", json={"phone": "9000000001"}).json()
        assert call["customer"]["orders"] and not call["customer"]["contacts"]
        address = f"/api/calls/{call['id']}"
        client.post(f"{address}/answer")
        client.post(f"{address}/form", json={"kind": "callback"})
        values = {"reason": "Delivery date", "call_on": settings.today().isoformat()}
        body = {"kind": "callback", "values": values}
        call = client.post(f"{address}/form/approve", json=body).json()
        reference = call["draft"]["reference"]
        assert [r["reference"] for r in call["customer"]["requests"]] == [reference]
        assert [t["reference"] for t in client.get("/api/overview").json()["todos"]] == [reference]
        assert (
            client.post(f"/api/requests/{reference}/done", json={"done": True}).status_code == 200
        )


def test_the_call_goes_on_without_hubspot(
    hub: PretendHub, settings: Settings, cookies: dict[str, str]
) -> None:
    hub.down = True
    with TestClient(create_app(settings, hub=hub.client()), cookies=cookies) as client:
        call = client.post("/api/sandbox/calls", json={"phone": "9000000001"}).json()
    assert call["customer"]["orders"]
    assert "HubSpot isn't responding" in call["customer"]["problem"]


async def test_a_missing_permission_is_named_and_nothing_else(
    hub: PretendHub, desk: HubSpotHelpDesk, caplog: pytest.LogCaptureFixture
) -> None:
    hub.missing = "crm.objects.tickets.write"
    with pytest.raises(CompanyDownError, match="may not do this"):
        await desk.file_request(SUNITA, VISIT, uuid4())
    assert "also needs one of: crm.objects.tickets.write" in caplog.text
    assert "9000000001" not in caplog.text
