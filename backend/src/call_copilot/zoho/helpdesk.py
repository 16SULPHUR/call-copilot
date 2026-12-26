"""Keeps requests in a Zoho Desk account.

Our words on the left, Zoho's on the right:

  customer      contact     found by email, else by phone and name together
  request       ticket      an approved form becomes one

It differs from HubSpot in two ways, because Zoho's free edition can do less:

- There are no fields of our own on a ticket. zoho/tables.py remembers what we need to know.
- There is no list of calls. So summaries and promises stay in another help desk, `calls`, which is
  our own one.

Everything the company's other teams do with a ticket happens in Zoho itself. When they close it
there, the support person sees that during the next call.
"""

import asyncio
import html
import logging
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from call_copilot.calls import phone
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.directory import (
    Contact,
    HelpDesk,
    Identity,
    NewRequest,
    OpenWork,
    RequestStatus,
    ServiceRequest,
    TicketField,
)
from call_copilot.memory import Histories
from call_copilot.zoho.client import RefusedError, ZohoClient
from call_copilot.zoho.tables import ZohoTicketRow

log = logging.getLogger(__name__)

type Details = dict[str, Any]

SHOW_AT_MOST = 50  # of one customer
OPEN_AT_MOST = 100  # on the home page. Zoho doesn't answer about more at once
# Zoho's search needs a moment to notice a new ticket: 67 seconds when we measured it. For so long,
# and some more to be safe, we believe what we did ourselves.
SEARCH_IS_BEHIND = timedelta(minutes=5)
CLOCKS_DIFFER = timedelta(minutes=1)  # between Zoho's computers and ours
SUBJECT_LENGTH = 255

STATUS = {
    "Open": RequestStatus.OPEN,
    "On Hold": RequestStatus.IN_PROGRESS,
    "Closed": RequestStatus.CLOSED,
}


class ZohoHelpDesk:
    """Has every method of `HelpDesk`, so it can be used wherever one is expected."""

    name = "Zoho Desk"

    def __init__(
        self,
        zoho: ZohoClient,
        calls: HelpDesk,
        database: Database,
        workspace_id: int,
        account: str,
        department: str,
        settings: Settings,
    ) -> None:
        self._zoho = zoho
        self._calls = calls
        self._database = database
        self._workspace = workspace_id
        self._account = account
        self._department = department
        self._country = settings.phone_country
        self._zone = ZoneInfo(settings.timezone)
        self._histories: Histories[list[ServiceRequest]] = Histories(self.name)

    async def ticket_fields(self) -> list[TicketField]:
        """See `HelpDesk.ticket_fields`."""
        answer = await self._zoho.get(
            "/organizationFields", module="tickets", departmentId=self._department
        )
        fields = [_ticket_field(its) for its in (answer or {}).get("data", [])]
        return sorted(filter(None, fields), key=lambda field: field.label.casefold())

    # ---------- Reading ----------

    async def history(self, who: Identity) -> tuple[list[ServiceRequest], list[Contact]]:
        """See `HelpDesk.history`."""
        requests = await self._histories.get(who.customer_id, lambda: self._requests(who))
        _, contacts = await self._calls.history(who)
        return requests, contacts

    async def _requests(self, who: Identity) -> list[ServiceRequest]:
        contact = await self._find_contact(who)
        if contact is None:
            return []
        tickets = await self._tickets_of(contact)
        ours = await self._ours([str(ticket["id"]) for ticket in tickets])
        requests = [self._request(ticket, ours.get(str(ticket["id"]))) for ticket in tickets]
        # `sorted` keeps the order of those that are equal, and Zoho sent the newest first.
        return sorted(requests, key=lambda request: request.opened_on, reverse=True)

    async def _tickets_of(self, contact: str) -> list[Details]:
        answer = await self._zoho.get(
            f"/contacts/{contact}/tickets", limit=str(SHOW_AT_MOST), sortBy="-createdTime"
        )
        tickets: list[Details] = (answer or {}).get("data") or []
        return [ticket for ticket in tickets if not ticket.get("isSpam")]

    async def _find_contact(self, who: Identity) -> str | None:
        """The number of the customer's contact in Zoho."""
        if known := await self._known_contact(who):
            its = await self._zoho.get(f"/contacts/{known}")
            if its and not (its.get("isTrashed") or its.get("isDeleted")):
                return known
        # We haven't worked with them yet, but the company may have, long before it had a copilot.
        if who.email and _searchable(who.email):
            for contact in await self._search(email=who.email):
                if (contact.get("email") or "").lower() == who.email.lower():
                    return str(contact["id"])
        if who.phone:
            # Whatever comes before it: people save a number with and without the country.
            ending = f"*{phone.national(who.phone)}"
            for field in ("phone", "mobile"):
                for contact in await self._search(**{field: ending}):
                    # Families share a phone. So a number alone isn't enough to show somebody's
                    # history.
                    names = (contact.get("firstName"), contact.get("lastName"))
                    same_name = " ".join(filter(None, names)).casefold() == who.name.casefold()
                    number = phone.standard(contact.get(field), self._country)
                    if same_name and number == who.phone:
                        return str(contact["id"])
        return None

    async def _known_contact(self, who: Identity) -> str | None:
        query = (
            select(ZohoTicketRow.contact_id)
            .where(*self._mine(), ZohoTicketRow.customer_id == who.customer_id)
            .where(ZohoTicketRow.contact_id.is_not(None))
            .order_by(ZohoTicketRow.changed_at.desc())
            .limit(1)
        )
        async with self._database.session() as session:
            return await session.scalar(query)

    async def _search(self, **what: str) -> list[Details]:
        answer = await self._zoho.get("/contacts/search", limit=str(SHOW_AT_MOST), **what)
        contacts: list[Details] = (answer or {}).get("data") or []
        return contacts

    async def open_work(self, since: date) -> OpenWork:
        """See `HelpDesk.open_work`. Only what came from the copilot: we know whose that is."""
        unfinished = (
            select(ZohoTicketRow)
            .where(*self._mine(), ZohoTicketRow.ticket_id.is_not(None), ~ZohoTicketRow.closed)
            .order_by(ZohoTicketRow.changed_at.desc())
            .limit(OPEN_AT_MOST)
        )
        async with self._database.session() as session:
            rows = list(await session.scalars(unfinished))
        tickets, calls = await asyncio.gather(self._look_up(rows), self._calls.open_work(since))
        requests, closed = [], []
        for row in rows:
            ticket = tickets.get(row.ticket_id or "")
            if datetime.now(UTC) - row.changed_at < SEARCH_IS_BEHIND:
                ticket = None
            elif ticket is None:
                continue  # somebody deleted it in Zoho
            request = self._request(ticket, row)
            if request.status is RequestStatus.CLOSED:
                closed.append(row.submission)
            else:
                requests.append((row.customer_id, request))
        if closed:  # so that we don't have to ask about them ever again
            async with self._database.begin() as session:
                done = update(ZohoTicketRow).where(ZohoTicketRow.submission.in_(closed))
                await session.execute(done.values(closed=True))
        return OpenWork(requests=requests, contacts=calls.contacts)

    async def _look_up(self, rows: list[ZohoTicketRow]) -> dict[str, Details]:
        """What Zoho knows about our tickets, by their id."""
        if not rows:
            return {}
        ids = ",".join(row.ticket_id for row in rows if row.ticket_id)
        answer = await self._zoho.get("/tickets/search", id=ids, limit=str(OPEN_AT_MOST))
        return {str(ticket["id"]): ticket for ticket in (answer or {}).get("data") or []}

    # ---------- Writing ----------

    async def file_request(self, who: Identity, request: NewRequest, submission: UUID) -> str:
        """See `HelpDesk.file_request`.

        Zoho can't tell us whether it has a ticket for this form already. So we write down what we
        are going to do before we do it. If there is such a note without a result, then an earlier
        try broke off, and we look around in Zoho first.
        """
        async with self._database.begin() as session:
            row = await session.get(ZohoTicketRow, submission)
            is_first_try = row is None
            if row is None:
                row = ZohoTicketRow(
                    submission=submission,
                    workspace_id=self._workspace,
                    account=self._account,
                    customer_id=who.customer_id,
                    changed_at=datetime.now(UTC),
                    **request.model_dump(exclude={"extra"}),
                )
                session.add(row)
        if row.reference:
            return row.reference
        contact = await self._find_contact(who) or await self._add_contact(who)
        # Before the ticket: another try has to look at the same contact, and Zoho's search may not
        # know a new one yet.
        await self._note(submission, account=self._account, contact_id=contact)
        ticket = None if is_first_try else await self._find_lost(contact, row)
        if ticket is None:
            ticket = await self._add_ticket(contact, request)
        reference = str(ticket["ticketNumber"])
        await self._note(
            submission,
            ticket_id=str(ticket["id"]),
            reference=reference,
            changed_at=datetime.now(UTC),
        )
        self._histories.forget(who.customer_id)
        return reference

    async def _note(self, submission: UUID, **known: Any) -> None:
        change = update(ZohoTicketRow).where(ZohoTicketRow.submission == submission)
        async with self._database.begin() as session:
            await session.execute(change.values(**known))

    async def _find_lost(self, contact: str, row: ZohoTicketRow) -> Details | None:
        """The ticket from an earlier try, if Zoho saved it although we never heard back."""
        tickets = await self._tickets_of(contact)
        ours = await self._ours([str(ticket["id"]) for ticket in tickets])
        for ticket in tickets:
            opened = datetime.fromisoformat(ticket["createdTime"])
            if (
                ticket["subject"] == _subject(row.subject)
                and opened > row.changed_at - CLOCKS_DIFFER
                and str(ticket["id"]) not in ours
            ):
                return ticket
        return None

    async def _add_ticket(self, contact: str, request: NewRequest) -> Details:
        details: Details = {
            "subject": _subject(request.subject),
            # Zoho shows this as part of a web page, in which < and & have a meaning.
            "description": html.escape(request.notes, quote=False).replace("\n", "<br>"),
            "contactId": contact,
            "departmentId": self._department,
            "status": "Open",
            "channel": "Phone",
        }
        if request.due_on:
            end_of_day = datetime.combine(request.due_on, clock(23, 59), self._zone)
            details["dueDate"] = end_of_day.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        extra = {name: value for name, value in request.extra.items() if name not in details}
        if not extra:
            return await self._zoho.post("/tickets", details)
        # Fields that the company added itself are in a list of their own.
        own = {name: value for name, value in extra.items() if name.startswith("cf_")}
        more = {name: value for name, value in extra.items() if name not in own}
        try:
            return await self._zoho.post(
                "/tickets", {**more, **details, **({"cf": own} if own else {})}
            )
        except RefusedError:
            # Somebody has changed or removed such a field in Zoho since it was linked. The same
            # values are also in the notes, so a ticket without the extra fields loses nothing.
            log.warning("Zoho refused the linked fields %s", ", ".join(extra))
            return await self._zoho.post("/tickets", details)

    async def _add_contact(self, who: Identity) -> str:
        first, _, last = who.name.rpartition(" ")  # Zoho insists on a last name
        details = {"firstName": first, "lastName": last, "email": who.email, "phone": who.phone}
        body = {name: value for name, value in details.items() if value}
        return str((await self._zoho.post("/contacts", body))["id"])

    async def close_request(self, reference: str, closed: bool) -> bool:
        """See `HelpDesk.close_request`."""
        ours = select(ZohoTicketRow).where(*self._mine(), ZohoTicketRow.reference == reference)
        async with self._database.session() as session:
            row = await session.scalar(ours)
        if row is None:
            return False  # only what came from the copilot, as on the home page
        change = {"status": "Closed" if closed else "Open"}
        if await self._zoho.patch(f"/tickets/{row.ticket_id}", change) is None:
            return False
        await self._note(row.submission, closed=closed, changed_at=datetime.now(UTC))
        self._histories.forget(row.customer_id)
        return True

    # ---------- Calls, which stay with us ----------

    async def log_contact(self, who: Identity, contact: Contact, submission: UUID) -> None:
        """See `HelpDesk.log_contact`."""
        await self._calls.log_contact(who, contact, submission)

    async def keep_promise(self, contact_id: int, kept_on: date | None) -> bool:
        """See `HelpDesk.keep_promise`."""
        return await self._calls.keep_promise(contact_id, kept_on)

    # ---------- Translating ----------

    def _mine(self) -> tuple[Any, Any]:
        """Every query needs both, so that no company ever sees another one's tickets."""
        return (
            ZohoTicketRow.workspace_id == self._workspace,
            ZohoTicketRow.account == self._account,
        )

    async def _ours(self, ids: list[str]) -> dict[str | None, ZohoTicketRow]:
        """Those of these tickets that the copilot filed, by their id."""
        if not ids:
            return {}
        query = select(ZohoTicketRow).where(*self._mine(), ZohoTicketRow.ticket_id.in_(ids))
        async with self._database.session() as session:
            return {row.ticket_id: row for row in await session.scalars(query)}

    def _request(self, ticket: Details | None, row: ZohoTicketRow | None) -> ServiceRequest:
        """At least one of the two is known: what Zoho says, and what we remember."""
        its = ticket or {}
        due, opened = its.get("dueDate"), its.get("createdTime")
        return ServiceRequest(
            reference=str(its.get("ticketNumber") or (row and row.reference)),
            kind=row.kind if row else None,
            status=STATUS.get(its.get("statusType") or "Open", RequestStatus.IN_PROGRESS),
            subject=its.get("subject") or (row and row.subject) or "Ticket without a title",
            notes=row.notes if row else "",
            order_number=row.order_number if row else None,
            opened_on=self._local_day(opened) if opened or not row else row.opened_on,
            # A colleague may have moved it, so what Zoho says comes first.
            due_on=self._local_day(due) if due else (row.due_on if row else None),
        )

    def _local_day(self, moment: str | None) -> date:
        """Zoho tells the time in UTC. A ticket from 2 in the morning counts for that day."""
        when = datetime.fromisoformat(moment) if moment else datetime.now(UTC)
        return when.astimezone(self._zone).date()


def _subject(text: str) -> str:
    return " ".join(text.split())[:SUBJECT_LENGTH]


def _searchable(text: str) -> bool:
    """In Zoho's search, some characters mean "anything" or separate two values."""
    return not set(text) & set("*,${}")


# Zoho's own fields that a form may fill in. The others are ours already, or Zoho does it itself.
STANDARD = {"priority", "category", "subCategory", "classification"}


def _ticket_field(its: Details) -> TicketField | None:
    """One of Zoho's fields in our words. None if a form can't fill it in."""
    name = str(its.get("apiName"))
    if name not in STANDARD and not name.startswith("cf_"):
        return None
    label = str(its.get("displayLabel") or name)
    match str(its.get("type")).lower():
        case "picklist":
            values = [value.get("value") for value in its.get("allowedValues") or [] if value]
            options = {str(value): str(value) for value in values if value and value != "-None-"}
            if options:
                return TicketField(name=name, label=label, type="choice", options=options)
        case "date":
            return TicketField(name=name, label=label, type="date")
        case "text" | "textarea":
            return TicketField(name=name, label=label, type="text")
    return None  # numbers, people, files: no field of ours has such a value
