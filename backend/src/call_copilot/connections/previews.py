"""Shows what arrives in each connected system, so that you can see that it works.

An admin sees the newest records from the company's own systems. A visitor of the demo has none. For
them, each system gets a card with two things that are kept apart:

- whether our own test account there works right now. Nothing else about that account is shown
- the visitor's own made-up requests and orders, the way they would arrive there

So nobody without an account can look into a real system, or write to it.
"""

import asyncio
import logging
import time
from datetime import timedelta

from pydantic import BaseModel

from call_copilot.calls.reasons import PROMISE_DAYS
from call_copilot.company.profile import Profile
from call_copilot.company.rules import readable_day
from call_copilot.company.words import present
from call_copilot.config import Settings
from call_copilot.connections.manager import Connections
from call_copilot.connections.service import Link, Service
from call_copilot.connections.tables import Kind
from call_copilot.directory import CompanyDirectory, CompanyDownError, RequestStatus
from call_copilot.people.sessions import Person

log = logging.getLogger(__name__)

SHOW_AT_MOST = 3
# All visitors share one answer. Otherwise a busy day of the demo would use up a free account.
ASK_AGAIN = 600  # seconds
ASK_AGAIN_IF_DOWN = 60

STATUS = {
    RequestStatus.OPEN: "Open",
    RequestStatus.IN_PROGRESS: "In progress",
    RequestStatus.CLOSED: "Closed",
}


class Shown(BaseModel):
    """One ticket or one order. The page draws it the way that system would."""

    number: str
    title: str
    customer: str | None
    state: str  # for the page, such as "open" or "shipped"
    status: str  # the same for people, in the system's own words
    since: str  # the day it was made
    due: str | None = None
    notes: str
    price_paise: int | None = None  # only an order has one


class Preview(BaseModel):
    service: str
    name: str
    kind: Kind
    is_example: bool  # the records are made up here, and not from the system itself
    works: bool | None  # None: there is no account that we could ask
    records: list[Shown]


class Checks:
    """Whether a system works, asked only now and then."""

    def __init__(self) -> None:
        self._known: dict[str, tuple[bool, float]] = {}
        self._asking = asyncio.Lock()

    async def works(self, service: str, link: Link) -> bool:
        async with self._asking:  # whoever comes second gets the first one's answer
            works, until = self._known.get(service, (False, 0.0))
            if time.monotonic() >= until:
                try:
                    await link.account()
                    works = True
                except CompanyDownError as error:
                    log.warning("the test account at %s doesn't work: %s", service, error)
                    works = False
                again = ASK_AGAIN if works else ASK_AGAIN_IF_DOWN
                self._known[service] = works, time.monotonic() + again
            return works


async def previews(
    person: Person,
    directory: CompanyDirectory,
    profile: Profile,
    connections: Connections,
    checks: Checks,
    settings: Settings,
) -> list[Preview]:
    if person.is_visitor:
        services = [service for service in connections.services if service.fits(profile)]
    else:
        services = await connections.used_by(person.workspace_id)

    async def of(service: Service) -> Preview:
        preview = Preview(
            service=service.key,
            name=service.name,
            kind=service.kind,
            is_example=person.is_visitor,
            works=True,
            records=[],
        )
        try:
            if service.kind is Kind.STORE:
                preview.records = await _orders(directory, profile, settings)
            else:
                preview.records = await _requests(service, person, directory, settings)
        except CompanyDownError as error:
            log.warning("no preview of %s: %s", service.key, error)
            preview.works = False
        if person.is_visitor:
            preview.works = await _test_account(service)
        return preview

    async def _test_account(service: Service) -> bool | None:
        # Only while everything here is a trial. How a real customer's systems are doing is nobody
        # else's business.
        if settings.environment != "sandbox":
            return None
        link = await connections.any_link(service)
        return await checks.works(service.key, link) if link else None

    return list(await asyncio.gather(*(of(service) for service in services)))


async def _requests(
    service: Service,
    person: Person,
    directory: CompanyDirectory,
    settings: Settings,
) -> list[Shown]:
    work = await directory.open_work(settings.today() - timedelta(days=PROMISE_DAYS))
    newest = sorted(work.requests, key=lambda r: (r[1].opened_on, r[1].reference), reverse=True)
    newest = newest[:SHOW_AT_MOST]
    names = await directory.names({customer_id for customer_id, _ in newest})
    # A visitor sees the words that this help desk itself has for a status. For a real ticket, we
    # only know our own, because a company can rename theirs.
    words = STATUS | service.statuses if person.is_visitor else STATUS
    return [
        Shown(
            number=request.reference,
            title=request.subject,
            customer=names.get(customer_id),
            state=request.status,
            status=words[request.status],
            since=readable_day(request.opened_on),
            due=readable_day(request.due_on) if request.due_on else None,
            notes=request.notes,
        )
        for customer_id, request in newest
    ]


async def _orders(
    directory: CompanyDirectory,
    profile: Profile,
    settings: Settings,
) -> list[Shown]:
    some = (await directory.search(""))[:SHOW_AT_MOST]
    customers = await asyncio.gather(*(directory.get(one.id) for one in some))
    shown = []
    for customer in customers:
        if customer and customer.orders:
            order = present(customer, profile, settings.today()).orders[0]
            state = profile.things.state(order.status)
            shown.append(
                Shown(
                    number=order.number,
                    title=", ".join(item.title for item in order.items),
                    customer=customer.name,
                    state=order.status,
                    status=state.label if state else order.status,
                    since=readable_day(order.started_on),
                    notes=order.line,
                    price_paise=sum(item.price_paise * item.quantity for item in order.items),
                )
            )
    return shown
