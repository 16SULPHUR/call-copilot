"""Keeps requests and earlier contact in a HubSpot account.

Our words on the left, HubSpot's on the right:

  customer      contact     found by our number, else by email, else by phone and name together
  request       ticket      an approved form becomes one
  contact       call        a saved summary becomes one

Everything the company's other teams do with a ticket happens in HubSpot itself. When they move it
along or close it there, the support person sees that during the next call.
"""

import asyncio
import html
import logging
import re
import time
from datetime import UTC, date, datetime
from datetime import time as clock
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from call_copilot.calls import phone
from call_copilot.config import Settings
from call_copilot.directory import (
    CompanyDownError,
    Contact,
    Identity,
    NewRequest,
    OpenWork,
    RequestStatus,
    ServiceRequest,
    TicketField,
)
from call_copilot.hubspot import fields as our
from call_copilot.hubspot.client import HubSpotClient, RefusedError
from call_copilot.memory import Memory

log = logging.getLogger(__name__)

type Properties = dict[str, Any]

TICKET_FIELDS = [
    "subject",
    "content",
    "hs_pipeline_stage",
    "createdate",
    our.CUSTOMER,
    our.KIND,
    our.ORDER,
    our.DUE_ON,
]
CALL_FIELDS = [
    "hs_timestamp",
    "hs_call_body",
    "hs_call_title",
    our.CUSTOMER,
    our.OUTCOME,
    our.PROMISE,
    our.PROMISE_ON,
    our.KEPT_ON,
]
# HubSpot's own numbers for "this ticket belongs to that contact", and the same for a call.
TICKET_TO_CONTACT, CALL_TO_CONTACT = 16, 194

SHOW_AT_MOST = 100
REST_SECONDS = 20  # after HubSpot failed to answer. See `history`


class HubSpotHelpDesk:
    """Has every method of `HelpDesk`, so it can be used wherever one is expected."""

    name = "HubSpot"

    def __init__(self, hub: HubSpotClient, settings: Settings) -> None:
        self._hub = hub
        self._pipeline_id = settings.hubspot_pipeline
        self._country = settings.phone_country
        self._zone = ZoneInfo(settings.timezone)
        self._stages: Stages | None = None
        self._histories: Memory[int, tuple[list[ServiceRequest], list[Contact]]] = Memory()
        self._resting_until = 0.0
        self._ticked_off = TickedOff()

    async def ticket_fields(self) -> list[TicketField]:
        """See `HelpDesk.ticket_fields`."""
        answer = await self._hub.get("/crm/v3/properties/tickets")
        fields = [our.ticket_field(its) for its in (answer or {"results": []})["results"]]
        return sorted(filter(None, fields), key=lambda field: field.label.casefold())

    # ---------- Reading ----------

    async def history(self, who: Identity) -> tuple[list[ServiceRequest], list[Contact]]:
        """See `HelpDesk.history`."""

        async def ask(_: int) -> tuple[list[ServiceRequest], list[Contact]]:
            # The screen wants to know this again after every spoken line. If each line first waited
            # for a HubSpot that doesn't answer, the transcript would fall behind the conversation.
            if time.monotonic() < self._resting_until:
                raise CompanyDownError(NO_HISTORY)
            try:
                return await self._history(who)
            except CompanyDownError as error:
                self._resting_until = time.monotonic() + REST_SECONDS
                log.warning("no history from HubSpot: %s", error)
                raise CompanyDownError(NO_HISTORY) from None

        return await self._histories.get(who.customer_id, ask)

    async def _history(self, who: Identity) -> tuple[list[ServiceRequest], list[Contact]]:
        contact = await self._find_contact(who)
        if contact is None:
            return [], []
        linked = contact.get("associations", {})
        stages, tickets, calls = await asyncio.gather(
            self._get_stages(),
            self._read("tickets", linked.get("tickets"), TICKET_FIELDS),
            self._read("calls", linked.get("calls"), CALL_FIELDS),
        )
        requests = [self._request(ticket, stages) for ticket in tickets]
        contacts = [self._contact(call) for call in calls]
        requests.sort(key=lambda request: (request.opened_on, request.reference), reverse=True)
        contacts.sort(key=lambda contact: (contact.happened_on, contact.id or 0), reverse=True)
        return requests, contacts

    async def _find_contact(self, who: Identity) -> Properties | None:
        """The customer's contact in HubSpot, with the numbers of their tickets and calls."""
        linked = {"associations": "tickets,calls", "properties": our.CUSTOMER}
        address = f"/crm/v3/objects/contacts/{who.customer_id}"
        if known := await self._hub.get(address, idProperty=our.CUSTOMER, **linked):
            return known
        # We haven't worked with them yet, but the company may have, long before it had a copilot.
        ways = [_filter("email", who.email.lower())] if who.email else []
        if who.phone:
            # HubSpot searches phone numbers without the country code.
            for name in ("phone", "mobilephone"):
                digits = phone.national(who.phone)
                ways.append(_filter(f"hs_searchable_calculated_{_SEARCHABLE[name]}", digits))
        if not ways:
            return None
        found = await self._search("contacts", ways, ["email", "firstname", "lastname"])
        for contact in found:
            theirs = contact["properties"]
            same_email = who.email and (theirs.get("email") or "").lower() == who.email.lower()
            # Families share a phone. So a number alone isn't enough to show somebody's history.
            name = " ".join(filter(None, (theirs.get("firstname"), theirs.get("lastname"))))
            if same_email or name.casefold() == who.name.casefold():
                return await self._hub.get(f"/crm/v3/objects/contacts/{contact['id']}", **linked)
        return None

    async def open_work(self, since: date) -> OpenWork:
        """See `HelpDesk.open_work`. Only what came from the copilot: we know whose that is."""
        stages = await self._get_stages()
        midnight = datetime.combine(since, clock(), self._zone)
        ours = {"propertyName": our.CUSTOMER, "operator": "HAS_PROPERTY"}
        is_open = {
            "propertyName": "hs_pipeline_stage",
            "operator": "IN",
            "values": sorted(stages.open),
        }
        recent = {
            "propertyName": "hs_timestamp",
            "operator": "GTE",
            "value": str(int(midnight.timestamp() * 1000)),
        }
        tickets, calls = await asyncio.gather(
            self._search("tickets", [[ours, is_open]], TICKET_FIELDS),
            self._search("calls", [[ours, recent]], CALL_FIELDS, newest_first="hs_timestamp"),
        )
        requests = [
            (customer, self._request(ticket, stages))
            for ticket in tickets
            if (customer := _customer(ticket)) is not None
        ]
        contacts = [
            (customer, self._contact(call))
            for call in calls
            if (customer := _customer(call)) is not None
        ]
        # HubSpot's search takes a few moments to notice a change. Without this, something you have
        # just ticked off would come back at once.
        return OpenWork(
            requests=[
                (customer, request)
                for customer, request in requests
                if not self._ticked_off.lately(request.reference)
            ],
            contacts=[
                (customer, contact)
                for customer, contact in contacts
                if not self._ticked_off.lately(str(contact.id))
            ],
        )

    async def _read(
        self, kind: str, linked: Properties | None, properties: list[str]
    ) -> list[Properties]:
        """The records behind the numbers. HubSpot may name one twice, for two sorts of link."""
        ids = {record["id"] for record in linked["results"]} if linked else set()
        newest = sorted(ids, key=int, reverse=True)[:SHOW_AT_MOST]
        if not newest:
            return []
        body = {"properties": properties, "inputs": [{"id": number} for number in newest]}
        answer = await self._hub.post(f"/crm/v3/objects/{kind}/batch/read", body)
        records: list[Properties] = answer["results"]
        return records

    async def _search(
        self,
        kind: str,
        ways: list[list[Properties]],
        properties: list[str],
        newest_first: str = "createdate",
    ) -> list[Properties]:
        """Records that fit at least one of the `ways`. Each way is a list of conditions."""
        body = {
            "filterGroups": [{"filters": conditions} for conditions in ways],
            "properties": properties,
            "sorts": [{"propertyName": newest_first, "direction": "DESCENDING"}],
            "limit": SHOW_AT_MOST,
        }
        answer = await self._hub.post(f"/crm/v3/objects/{kind}/search", body)
        records: list[Properties] = answer["results"]
        return records

    async def _get_stages(self) -> "Stages":
        """The steps of a ticket. Every company names its own, so we have to ask."""
        if self._stages is None:
            answer = await self._hub.get("/crm/v3/pipelines/tickets")
            pipelines = sorted((answer or {"results": []})["results"], key=_position)
            for pipeline in pipelines:
                if self._pipeline_id in ("", pipeline["id"]):
                    self._stages = Stages(pipeline, pipelines)
                    break
            else:
                raise CompanyDownError(
                    "HubSpot has no such pipeline. Check COPILOT_HUBSPOT_PIPELINE."
                )
        return self._stages

    # ---------- Writing ----------

    async def file_request(self, who: Identity, request: NewRequest, submission: UUID) -> str:
        """See `HelpDesk.file_request`."""
        stages = await self._get_stages()
        properties = {
            "subject": request.subject,
            "content": request.notes,
            "hs_pipeline": stages.pipeline,
            "hs_pipeline_stage": stages.first,
            our.KIND: request.kind,
            our.ORDER: request.order_number,
            our.DUE_ON: request.due_on.isoformat() if request.due_on else None,
        }
        # The extra ones come first, so that they can never replace one of ours.
        complete = {**request.extra, **properties}
        try:
            return await self._add("tickets", who, complete, submission, TICKET_TO_CONTACT)
        except RefusedError:
            if not request.extra:
                raise
            # Somebody has changed or removed such a field in HubSpot since it was linked. The same
            # values are also in the notes, so a ticket without the extra fields loses nothing.
            log.warning("HubSpot refused the linked fields %s", ", ".join(request.extra))
            return await self._add("tickets", who, properties, submission, TICKET_TO_CONTACT)

    async def log_contact(self, who: Identity, contact: Contact, submission: UUID) -> None:
        """See `HelpDesk.log_contact`."""
        properties = {
            "hs_timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "hs_call_title": "Call",
            "hs_call_status": "COMPLETED",
            "hs_call_direction": "INBOUND",
            # HubSpot shows this as part of a web page, in which < and & have a meaning.
            "hs_call_body": html.escape(contact.summary, quote=False),
            our.OUTCOME: contact.outcome,
            our.PROMISE: contact.promise,
            our.PROMISE_ON: contact.promise_on.isoformat() if contact.promise_on else None,
        }
        await self._add("calls", who, properties, submission, CALL_TO_CONTACT)

    async def _add(
        self, kind: str, who: Identity, properties: Properties, submission: UUID, link: int
    ) -> str:
        """Adds a record for this customer, unless it is there already. Returns its number."""
        address = f"/crm/v3/objects/{kind}/{submission}"
        # A first try may have worked although we never heard back. So look before adding.
        if known := await self._hub.get(address, idProperty=our.SUBMISSION):
            return str(known["id"])
        contact = await self._find_contact(who) or await self._add_contact(who)
        if contact["properties"].get(our.CUSTOMER) != str(who.customer_id):
            await self._hub.patch(
                f"/crm/v3/objects/contacts/{contact['id']}",
                {"properties": {our.CUSTOMER: str(who.customer_id)}},
            )
        to_contact = {"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": link}
        body = {
            "properties": {
                **{name: value for name, value in properties.items() if value is not None},
                our.CUSTOMER: str(who.customer_id),
                our.SUBMISSION: str(submission),
            },
            "associations": [{"to": {"id": contact["id"]}, "types": [to_contact]}],
        }
        added = await self._hub.post(f"/crm/v3/objects/{kind}", body)
        self._histories.forget(who.customer_id)
        return str(added["id"])

    async def _add_contact(self, who: Identity) -> Properties:
        first, _, last = who.name.partition(" ")
        details = {"firstname": first, "lastname": last, "email": who.email, "phone": who.phone}
        properties = {name: value for name, value in details.items() if value}
        properties[our.CUSTOMER] = str(who.customer_id)
        try:
            return await self._hub.post("/crm/v3/objects/contacts", {"properties": properties})
        except RefusedError:
            # Added a moment ago, but the search doesn't know it yet. Their number is always exact.
            address = f"/crm/v3/objects/contacts/{who.customer_id}"
            if known := await self._hub.get(address, idProperty=our.CUSTOMER):
                return known
            raise

    async def close_request(self, reference: str, closed: bool) -> bool:
        """See `HelpDesk.close_request`."""
        stages = await self._get_stages()
        stage = stages.closed if closed else stages.first
        return await self._change("tickets", reference, {"hs_pipeline_stage": stage}, closed)

    async def keep_promise(self, contact_id: int, kept_on: date | None) -> bool:
        """See `HelpDesk.keep_promise`."""
        # HubSpot empties a field when it gets an empty text.
        day = {our.KEPT_ON: kept_on.isoformat() if kept_on else ""}
        return await self._change("calls", str(contact_id), day, kept_on is not None)

    async def _change(self, kind: str, number: str, change: Properties, is_done: bool) -> bool:
        if not number.isdigit():  # it becomes part of an address, so nothing else may get through
            return False
        address = f"/crm/v3/objects/{kind}/{number}"
        record = await self._hub.get(address, properties=our.CUSTOMER)
        customer = _customer(record) if record else None
        if customer is None:
            return False  # only what came from the copilot, as on the home page
        await self._hub.patch(address, {"properties": change})
        self._ticked_off.note(number, is_done)
        self._histories.forget(customer)
        return True

    # ---------- Translating ----------

    def _request(self, ticket: Properties, stages: "Stages") -> ServiceRequest:
        its = ticket["properties"]
        return ServiceRequest(
            reference=ticket["id"],
            kind=its.get(our.KIND) or None,
            status=stages.status(its.get("hs_pipeline_stage")),
            subject=its.get("subject") or "Ticket without a title",
            notes=its.get("content") or "",
            order_number=its.get(our.ORDER) or None,
            opened_on=self._local_day(its["createdate"]),
            due_on=_day(its.get(our.DUE_ON)),
        )

    def _contact(self, call: Properties) -> Contact:
        its = call["properties"]
        return Contact(
            id=int(call["id"]),
            channel="Phone",
            summary=_plain(its.get("hs_call_body")) or its.get("hs_call_title") or "Call",
            happened_on=self._local_day(its["hs_timestamp"]),
            outcome=its.get(our.OUTCOME) or None,
            promise=its.get(our.PROMISE) or None,
            promise_on=_day(its.get(our.PROMISE_ON)),
            promise_kept_on=_day(its.get(our.KEPT_ON)),
        )

    def _local_day(self, moment: str) -> date:
        """HubSpot tells the time in UTC. A call at 2 in the morning counts for that day."""
        return datetime.fromisoformat(moment).astimezone(self._zone).date()


NO_HISTORY = "HubSpot isn't responding, so requests and earlier contact are missing."
_SEARCHABLE = {"phone": "phone_number", "mobilephone": "mobile_number"}


class Stages:
    """What the steps of the company's tickets mean for us."""

    def __init__(self, pipeline: Properties, pipelines: list[Properties]) -> None:
        self.pipeline: str = pipeline["id"]
        steps = sorted(pipeline["stages"], key=_position)
        self.first = next(step["id"] for step in steps if not _is_closed(step))
        self.closed = next((step["id"] for step in steps if _is_closed(step)), steps[-1]["id"])
        # A customer's tickets can be in any pipeline, such as the one of the repair team.
        every = [step for each in pipelines for step in sorted(each["stages"], key=_position)]
        self.open = {step["id"] for step in every if not _is_closed(step)}
        self._new = {
            next((s["id"] for s in sorted(each["stages"], key=_position)), "") for each in pipelines
        }

    def status(self, stage: str | None) -> RequestStatus:
        if stage not in self.open:
            return RequestStatus.CLOSED
        return RequestStatus.OPEN if stage in self._new else RequestStatus.IN_PROGRESS


class TickedOff:
    """What was ticked off in the last minute."""

    def __init__(self) -> None:
        self._when: dict[str, float] = {}

    def note(self, number: str, is_done: bool) -> None:
        now = time.monotonic()
        self._when = {n: when for n, when in self._when.items() if now - when < 60}
        if is_done:
            self._when[number] = now
        else:
            self._when.pop(number, None)

    def lately(self, number: str) -> bool:
        return time.monotonic() - self._when.get(number, -60) < 60


def _is_closed(stage: Properties) -> bool:
    return bool(stage.get("metadata", {}).get("ticketState") == "CLOSED")


def _position(thing: Properties) -> int:
    return int(thing.get("displayOrder", 0))


def _filter(name: str, value: str) -> list[Properties]:
    return [{"propertyName": name, "operator": "EQ", "value": value}]


def _customer(record: Properties) -> int | None:
    """Whose it is. None for a record that didn't come from the copilot, or was changed by hand."""
    number = record["properties"].get(our.CUSTOMER) or ""
    return int(number) if number.isdigit() else None


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text[:10]) if text else None


def _plain(text: str | None) -> str:
    """The text without the web page's marks around it. People write calls in HubSpot, too."""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text or "")).split())
