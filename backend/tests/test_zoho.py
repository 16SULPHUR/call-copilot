"""The help desk in Zoho Desk: finding a customer, filing tickets, reading them back."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select, update

from call_copilot.config import Settings
from call_copilot.connections.service import Connected
from call_copilot.database import Database
from call_copilot.directory import (
    CompanyDownError,
    Contact,
    Identity,
    KeysRefusedError,
    NewRequest,
    RequestStatus,
    TicketField,
)
from call_copilot.errors import BadValueError
from call_copilot.people.tables import TEAM, WorkspaceRow
from call_copilot.sandbox.helpdesk import SandboxHelpDesk
from call_copilot.zoho import client as client_module
from call_copilot.zoho.client import RefusedError, trade_code
from call_copilot.zoho.connection import ZohoService
from call_copilot.zoho.helpdesk import ZohoHelpDesk
from call_copilot.zoho.tables import ZohoTicketRow
from tests.conftest import forget_calls, open_database
from tests.pretend_zoho import (
    ACCOUNT,
    CLIENT_ID,
    CLIENT_SECRET,
    CODE,
    DEPARTMENT,
    TOKEN,
    PretendZoho,
    days_ago,
)

# Ids that no demo customer has, so that their earlier contact doesn't get in the way.
SUNITA = Identity(
    customer_id=9001, name="Sunita Rao", phone="+919000000001", email="sunita@example.com"
)
REKHA = Identity(customer_id=9006, name="Rekha Mehta", phone="+919000000005", email=None)
VISIT = NewRequest(
    kind="repair",
    order_number="HA1001",
    subject="Repair visit for Mixer grinder",
    notes="Problem: <won't> turn & smells\nHome on: Monday",
    opened_on=date(2026, 1, 15),
    due_on=date(2026, 1, 17),
)

type MakeDesk = Callable[..., ZohoHelpDesk]

# Runs the tests below that start with "async".
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def zoho(monkeypatch: pytest.MonkeyPatch) -> PretendZoho:
    monkeypatch.setattr(client_module, "WAIT_SECONDS", 0)
    return PretendZoho()


@pytest.fixture(autouse=True)
def nothing_filed(settings: Settings) -> Iterator[None]:
    yield

    async def clean() -> None:
        async with open_database() as database:
            await forget_calls(database)
            async with database.begin() as session:
                await session.execute(delete(ZohoTicketRow))
                await session.execute(delete(WorkspaceRow).where(WorkspaceRow.id != TEAM))

    asyncio.run(clean())


@pytest.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    async with open_database() as database:
        yield database


@pytest.fixture
def make_desk(zoho: PretendZoho, database: Database, settings: Settings) -> MakeDesk:
    """A new desk has no memory, as after a restart."""

    def make(workspace: int = TEAM, account: str = ACCOUNT) -> ZohoHelpDesk:
        calls = SandboxHelpDesk(database, workspace)
        return ZohoHelpDesk(
            zoho.client(), calls, database, workspace, account, DEPARTMENT, settings
        )

    return make


@pytest.fixture
def desk(make_desk: MakeDesk) -> ZohoHelpDesk:
    return make_desk()


async def some_time_later(database: Database) -> None:
    """Long enough for Zoho's search to have noticed everything."""
    earlier = ZohoTicketRow.changed_at - timedelta(minutes=5)
    async with database.begin() as session:
        await session.execute(update(ZohoTicketRow).values(changed_at=earlier))


# ---------- Filing ----------


async def test_a_form_becomes_a_ticket_of_a_new_contact(
    zoho: PretendZoho, desk: ZohoHelpDesk
) -> None:
    reference = await desk.file_request(SUNITA, VISIT, uuid4())
    contact, ticket = zoho.only_contact(), zoho.only_ticket()
    assert (contact["firstName"], contact["lastName"]) == ("Sunita", "Rao")
    assert ticket["subject"] == VISIT.subject
    # Zoho shows it as part of a web page.
    assert ticket["description"] == ("Problem: &lt;won't&gt; turn &amp; smells<br>Home on: Monday")
    assert ticket["dueDate"] == "2026-01-17T18:29:00.000Z"  # the end of that day in India
    (request,), _ = await desk.history(SUNITA)
    assert request.reference == reference == ticket["ticketNumber"]
    assert request.model_dump(exclude={"reference", "status", "opened_on"}) == VISIT.model_dump(
        exclude={"opened_on", "extra"}
    )
    assert request.status is RequestStatus.OPEN


async def test_a_long_subject_and_a_single_name_fit(zoho: PretendZoho, desk: ZohoHelpDesk) -> None:
    who = SUNITA.model_copy(update={"name": "Sunita"})
    long = VISIT.model_copy(update={"subject": "word \n" * 100, "due_on": None})
    await desk.file_request(who, long, uuid4())
    assert zoho.only_contact()["lastName"] == "Sunita"
    assert zoho.only_ticket()["subject"].startswith("word word word")


async def test_nothing_is_filed_twice(zoho: PretendZoho, desk: ZohoHelpDesk) -> None:
    submission = uuid4()
    zoho.add_contact(lastName="Rao", email="Sunita@Example.com")
    first = await desk.file_request(SUNITA, VISIT, submission)
    assert await desk.file_request(SUNITA, VISIT, submission) == first
    # The same words again in another form are another request.
    assert await desk.file_request(SUNITA, VISIT, uuid4()) != first
    assert (len(zoho.contacts), len(zoho.tickets)) == (1, 2)


async def test_a_contact_whose_answer_got_lost(zoho: PretendZoho, desk: ZohoHelpDesk) -> None:
    """Zoho saved it, but we never heard back. The person clicks again."""
    zoho.lose_answer_of = "POST /contacts"
    submission = uuid4()
    with pytest.raises(CompanyDownError):
        await desk.file_request(SUNITA, VISIT, submission)
    await desk.file_request(SUNITA, VISIT, submission)
    assert (len(zoho.contacts), len(zoho.tickets)) == (1, 1)


async def test_a_ticket_whose_answer_got_lost(zoho: PretendZoho, make_desk: MakeDesk) -> None:
    zoho.search_is_behind = True  # so the search can't help to find the new contact again
    zoho.lose_answer_of = "POST /tickets"
    submission = uuid4()
    with pytest.raises(CompanyDownError):
        await make_desk().file_request(SUNITA, VISIT, submission)
    # The next click may come after a restart, and after yet another failure.
    zoho.lose_answer_of = f"GET /contacts/{zoho.only_contact()['id']}/tickets"
    with pytest.raises(CompanyDownError):
        await make_desk().file_request(SUNITA, VISIT, submission)
    reference = await make_desk().file_request(SUNITA, VISIT, submission)
    assert reference == zoho.only_ticket()["ticketNumber"]
    assert len(zoho.contacts) == 1


async def test_somebody_elses_ticket_is_not_taken_for_a_lost_one(
    zoho: PretendZoho, desk: ZohoHelpDesk
) -> None:
    contact = zoho.add_contact(lastName="Rao", email="sunita@example.com")
    zoho.add_ticket(contact, VISIT.subject, createdTime=days_ago(3))  # an old one, by hand
    filed = await desk.file_request(SUNITA, VISIT, uuid4())  # belongs to another form
    zoho.down, submission = True, uuid4()
    with pytest.raises(CompanyDownError):
        await desk.file_request(SUNITA, VISIT, submission)
    zoho.down = False
    assert await desk.file_request(SUNITA, VISIT, submission) != filed
    assert len(zoho.tickets) == 3


# ---------- Finding the customer ----------


async def test_a_customer_zoho_knows_already(zoho: PretendZoho, desk: ZohoHelpDesk) -> None:
    zoho.add_contact(firstName="Someone", lastName="Else", email="sunita@example.com.au")
    contact = zoho.add_contact(lastName="R.", email="sunita@example.com")
    zoho.add_ticket(contact, "Old one", "Closed", createdTime=days_ago(9))
    zoho.add_ticket(contact, "Waiting for a part", "On Hold", createdTime=days_ago(2))
    zoho.add_ticket(contact, "Buy now!!!", isSpam=True)
    requests, _ = await desk.history(SUNITA)
    assert [(request.subject, request.status) for request in requests] == [
        ("Waiting for a part", RequestStatus.IN_PROGRESS),
        ("Old one", RequestStatus.CLOSED),
    ]
    assert (requests[0].kind, requests[0].notes) == (None, "")


async def test_a_shared_phone_is_not_enough(zoho: PretendZoho, make_desk: MakeDesk) -> None:
    anil = zoho.add_contact(firstName="Anil", lastName="Mehta", phone="+919000000005")
    zoho.add_ticket(anil, "Private")
    assert await make_desk().history(REKHA) == ([], [])
    rekha = zoho.add_contact(firstName="Rekha", lastName="Mehta", mobile="090000 00005")
    zoho.add_ticket(rekha, "Hers, but written with spaces")
    # Zoho's search compares the text, so a number with spaces in it isn't found.
    assert await make_desk().history(REKHA) == ([], [])
    rekha = zoho.add_contact(firstName="REKHA", lastName="Mehta", mobile="09000000005")
    zoho.add_ticket(rekha, "Hers")
    (request,), _ = await make_desk().history(REKHA)
    assert request.subject == "Hers"


async def test_an_email_cannot_search_for_everybody(zoho: PretendZoho, desk: ZohoHelpDesk) -> None:
    zoho.add_contact(lastName="Else", email="other@example.com")
    who = REKHA.model_copy(update={"email": "*", "phone": None})
    assert await desk.history(who) == ([], [])
    assert zoho.requests == []


async def test_a_contact_that_was_deleted_is_added_again(
    zoho: PretendZoho, make_desk: MakeDesk
) -> None:
    await make_desk().file_request(SUNITA, VISIT, uuid4())
    old = zoho.only_contact()
    zoho.searchable.clear()
    old["isTrashed"] = True
    assert await make_desk().history(SUNITA) == ([], [])
    await make_desk().file_request(SUNITA, VISIT, uuid4())
    assert len(zoho.contacts) == 2


# ---------- What happens in Zoho afterwards ----------


async def test_closing_and_opening_again(zoho: PretendZoho, desk: ZohoHelpDesk) -> None:
    reference = await desk.file_request(SUNITA, VISIT, uuid4())
    today = datetime.now(UTC).date()
    for closed, status in ((True, RequestStatus.CLOSED), (False, RequestStatus.OPEN)):
        assert await desk.close_request(reference, closed)
        assert zoho.only_ticket()["status"] == ("Closed" if closed else "Open")
        (request,), _ = await desk.history(SUNITA)
        assert request.status is status
        assert len((await desk.open_work(today)).requests) == (0 if closed else 1)


async def test_only_our_own_tickets_can_be_closed_here(
    zoho: PretendZoho, desk: ZohoHelpDesk
) -> None:
    number = zoho.add_ticket(zoho.add_contact(lastName="Else"), "Made in Zoho")
    assert not await desk.close_request(zoho.tickets[number]["ticketNumber"], True)
    assert not await desk.close_request("../contacts", True)
    assert zoho.requests == []


async def test_open_work_follows_what_colleagues_do_in_zoho(
    zoho: PretendZoho, desk: ZohoHelpDesk, database: Database, today: date
) -> None:
    for subject in ("Stays", "Gets closed", "Gets deleted", "Gets moved"):
        await desk.file_request(SUNITA, VISIT.model_copy(update={"subject": subject}), uuid4())
    zoho.add_ticket(zoho.only_contact()["id"], "Made in Zoho")
    number = {ticket["subject"]: ticket["id"] for ticket in zoho.tickets.values()}
    await some_time_later(database)
    zoho.change_ticket(number["Gets closed"], status="Closed")
    zoho.delete_ticket(number["Gets deleted"])
    zoho.change_ticket(number["Gets moved"], status="On Hold", dueDate="2026-02-01T10:00:00.000Z")
    work = await desk.open_work(today)
    assert {
        (customer, request.subject, request.status, request.due_on)
        for customer, request in work.requests
    } == {
        (SUNITA.customer_id, "Stays", RequestStatus.OPEN, date(2026, 1, 17)),
        (SUNITA.customer_id, "Gets moved", RequestStatus.IN_PROGRESS, date(2026, 2, 1)),
    }
    # The closed one is remembered, so the next time we don't ask about it.
    async with database.session() as session:
        closed = select(func.count()).select_from(ZohoTicketRow).where(ZohoTicketRow.closed)
        assert await session.scalar(closed) == 1


async def test_what_we_just_did_counts_more_than_a_slow_search(
    zoho: PretendZoho, desk: ZohoHelpDesk, database: Database, today: date
) -> None:
    zoho.search_is_behind = True
    reference = await desk.file_request(SUNITA, VISIT, uuid4())
    assert len((await desk.open_work(today)).requests) == 1  # the search doesn't know it yet
    # Closed in Zoho long ago, and opened again here. The search still believes it is closed.
    zoho.search_is_behind = False
    zoho.change_ticket(zoho.only_ticket()["id"], status="Closed")
    zoho.search_is_behind = True
    await desk.close_request(reference, False)
    assert len((await desk.open_work(today)).requests) == 1
    await some_time_later(database)
    assert (await desk.open_work(today)).requests == []


async def test_without_work_zoho_is_not_asked(
    zoho: PretendZoho, desk: ZohoHelpDesk, today: date
) -> None:
    assert (await desk.open_work(today)).requests == []
    assert zoho.requests == []


# ---------- Fields of Zoho's own ----------


async def test_a_ticket_also_gets_the_companys_own_fields(
    zoho: PretendZoho, desk: ZohoHelpDesk, caplog: pytest.LogCaptureFixture
) -> None:
    zoho.fields += [
        {
            "apiName": "priority",
            "displayLabel": "Priority",
            "type": "Picklist",
            "allowedValues": [{"value": "-None-"}, {"value": "High"}],
        },
        {"apiName": "cf_city", "displayLabel": "City", "type": "Text"},
        {"apiName": "cf_weight", "displayLabel": "Weight", "type": "Number"},
        {"apiName": "category", "displayLabel": "Category", "type": "Picklist"},  # no choices
    ]
    assert await desk.ticket_fields() == [
        TicketField(name="cf_city", label="City", type="text"),
        TicketField(name="priority", label="Priority", type="choice", options={"High": "High"}),
    ]
    extra = {"priority": "High", "cf_city": "Pune", "subject": "Something else"}
    await desk.file_request(SUNITA, VISIT.model_copy(update={"extra": extra}), uuid4())
    ticket = zoho.only_ticket()
    assert (ticket["priority"], ticket["cf"]) == ("High", {"cf_city": "Pune"})
    assert ticket["subject"] == VISIT.subject  # an extra field can't replace one of ours

    # Somebody has removed the field in Zoho since. The ticket is worth more than the field.
    gone = {"cf_gone": "x"}
    await desk.file_request(REKHA, VISIT.model_copy(update={"extra": gone}), uuid4())
    assert len(zoho.tickets) == 2
    assert "refused the linked fields cf_gone" in caplog.text


async def test_a_refusal_names_the_field_and_nothing_private(
    zoho: PretendZoho, desk: ZohoHelpDesk, caplog: pytest.LogCaptureFixture
) -> None:
    contact = zoho.add_contact(lastName="Rao", email="sunita@example.com")
    with pytest.raises(RefusedError, match="didn't accept this"):
        await zoho.client().post("/tickets", {"contactId": contact, "subject": "x", "colour": "x"})
    assert "colour, departmentId" in caplog.text
    assert "INVALID_DATA" in caplog.text
    assert "90000" not in caplog.text and "@" not in caplog.text


# ---------- Calls ----------


async def test_calls_stay_with_us(zoho: PretendZoho, desk: ZohoHelpDesk, today: date) -> None:
    said = Contact(
        channel="Phone",
        summary="Will call back",
        happened_on=today,
        outcome="follow_up",
        promise="Call back",
        promise_on=today,
    )
    await desk.history(SUNITA)  # remembered for a minute, and still the call shows up at once
    submission = uuid4()
    await desk.log_contact(SUNITA, said, submission)
    await desk.log_contact(SUNITA, said, submission)
    _, (contact,) = await desk.history(SUNITA)
    assert contact.model_dump(exclude={"id"}) == said.model_dump(exclude={"id"})
    ours = [found for who, found in (await desk.open_work(today)).contacts if who == 9001]
    assert ours == [contact]
    assert contact.id and await desk.keep_promise(contact.id, today)
    _, (contact,) = await desk.history(SUNITA)
    assert contact.promise_kept_on == today
    assert zoho.tickets == {}


# ---------- Who may see what ----------


async def test_companies_and_accounts_are_kept_apart(
    zoho: PretendZoho, make_desk: MakeDesk, database: Database, today: date
) -> None:
    async with database.begin() as session:
        other = WorkspaceRow(created_at=datetime.now(UTC))
        session.add(other)
        await session.flush()
    reference = await make_desk().file_request(SUNITA, VISIT, uuid4())
    zoho.requests.clear()
    # Another company. And the same one, after it has connected another Zoho account.
    for stranger in (make_desk(workspace=other.id), make_desk(account="60000")):
        assert (await stranger.open_work(today)).requests == []
        assert not await stranger.close_request(reference, True)
        assert zoho.requests == []


# ---------- When something is wrong ----------


async def test_zoho_does_not_answer(
    zoho: PretendZoho, desk: ZohoHelpDesk, caplog: pytest.LogCaptureFixture
) -> None:
    zoho.too_many = 2  # it just has to wait
    await desk.history(SUNITA)
    zoho.down = True
    zoho.requests.clear()
    for _ in range(3):
        with pytest.raises(CompanyDownError, match="requests and earlier contact are missing"):
            await desk.history(REKHA)
    # Only the first tried. The others didn't wait for an answer that never comes.
    assert caplog.text.count("Zoho can't be reached") == 1


@pytest.mark.parametrize(
    ("problem", "message"),
    [
        ({"keys_are_good": False, "pass_is_good": False}, "refuses our keys"),
        ({"missing": True}, "may not do this"),
        ({"used_up": True}, "used up its requests"),
        ({"too_many": 9}, "isn't responding"),
    ],
)
async def test_problems_are_explained_without_private_details(
    zoho: PretendZoho,
    desk: ZohoHelpDesk,
    caplog: pytest.LogCaptureFixture,
    problem: dict[str, bool | int],
    message: str,
) -> None:
    await desk.ticket_fields()  # gets a pass
    for name, value in problem.items():
        setattr(zoho, name, value)
    # Our own log. The library that sends the messages has one too, and __main__.py turns it off.
    with (
        caplog.at_level(logging.INFO, "call_copilot"),
        pytest.raises(CompanyDownError, match=message),
    ):
        await desk.file_request(SUNITA, VISIT, uuid4())
    ours = [record.getMessage() for record in caplog.records if "call_copilot" in record.name]
    assert ours
    for private in ("90000", "@", "Sunita", CLIENT_SECRET, TOKEN, "pass-"):
        assert private not in " ".join(ours)


async def test_a_pass_is_used_until_it_ends(
    zoho: PretendZoho, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = zoho.client()
    await asyncio.gather(*(client.get("/tickets", limit="1") for _ in range(4)))
    assert zoho.passes == 1
    zoho.pass_is_good = False  # taken back early
    await client.get("/tickets", limit="1")
    assert zoho.passes == 2
    monkeypatch.setattr(client_module, "NEW_PASS_BEFORE", 3601)  # each one ends right away
    zoho.pass_is_good = False
    await client.get("/tickets", limit="1")
    await client.get("/tickets", limit="1")
    assert zoho.passes == 4


# ---------- Connecting ----------


async def test_a_code_becomes_a_lasting_token_only_once(zoho: PretendZoho) -> None:
    async def trade(client_id: str = CLIENT_ID, secret: str = CLIENT_SECRET) -> str:
        return await trade_code("in", client_id, secret, CODE, zoho.transport())

    with pytest.raises(BadValueError, match="client ID"):
        await trade(client_id="1000.OTHER")
    with pytest.raises(BadValueError, match="client secret"):
        await trade(secret="other")  # noqa: S106
    assert await trade() == TOKEN
    with pytest.raises(BadValueError, match="works once"):
        await trade()
    zoho.down = True
    with pytest.raises(CompanyDownError, match="isn't responding"):
        await trade()


TYPED = {"place": "in", "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "code": CODE}


async def test_connecting_an_account(
    zoho: PretendZoho, database: Database, settings: Settings
) -> None:
    service = ZohoService(database, settings, zoho.transport())
    connected = await service.connect(service.read(TYPED))
    assert connected == Connected(
        account="Test Shop",
        keys={
            "place": "in",
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "refresh_token": TOKEN,
            "account": ACCOUNT,
            "department": DEPARTMENT,
        },
    )
    link = service.open(connected.keys, TEAM)
    reference = await link.help_desk.file_request(SUNITA, VISIT, uuid4())
    assert reference == zoho.only_ticket()["ticketNumber"]
    assert await link.account() == "Test Shop"
    await link.close()


async def test_the_secret_in_the_field_for_the_code(
    zoho: PretendZoho, database: Database, settings: Settings
) -> None:
    service = ZohoService(database, settings, zoho.transport())
    with pytest.raises(BadValueError, match="client secret again"):
        await service.connect({**TYPED, "code": CLIENT_SECRET})
    assert zoho.code_is_good  # nobody asked Zoho, so a real code would still work


async def test_connecting_says_what_is_missing(
    zoho: PretendZoho, database: Database, settings: Settings
) -> None:
    service = ZohoService(database, settings, zoho.transport())
    zoho.missing = True
    with pytest.raises(CompanyDownError, match="permissions"):
        await service.connect(TYPED)
    zoho.missing, zoho.code_is_good, zoho.departments = False, True, []
    with pytest.raises(BadValueError, match="no department"):
        await service.connect(TYPED)
    zoho.code_is_good, zoho.organizations = True, []
    with pytest.raises(BadValueError, match="no Zoho Desk yet"):
        await service.connect(TYPED)


async def test_keys_that_were_taken_back(
    zoho: PretendZoho, database: Database, settings: Settings
) -> None:
    service = ZohoService(database, settings, zoho.transport())
    link = service.open((await service.connect(TYPED)).keys, TEAM)
    zoho.keys_are_good = False
    with pytest.raises(KeysRefusedError):
        await link.account()
