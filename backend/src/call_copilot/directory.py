"""The boundary between the copilot and the company's own systems.

Why: in real life, customers and orders live in someone else's software. So the rest of the copilot
never reads the company's tables. It asks a `CustomerDirectory`, and only knows the types below.

How: a company usually has two systems, and each of them can be swapped on its own.

  customers and orders     sandbox/directory.py (our made-up tables) or shopify/directory.py
  requests and contact     sandbox/helpdesk.py  (our made-up tables), hubspot/helpdesk.py or
                           zoho/helpdesk.py

The first kind is a `CompanyDirectory`. It has a `HelpDesk`, the second kind, and passes on what
belongs there. Each company chooses one of each on the Connections page, see connections/. Nothing
else in the copilot notices which.
"""

import re
from abc import ABC, abstractmethod
from datetime import date
from enum import StrEnum
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from call_copilot.errors import NotFoundError


class RequestStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"


class Effect(StrEnum):
    """What an action does in the company's system. The company chooses the words and the rules, but
    each kind of change has to be programmed once for every system."""

    CANCEL = "cancel"  # cancel the order, and give the money back
    UPDATE = "update"  # only change what is known about it


class CompanyDownError(ConnectionError):
    """The company's system can't answer now. The message is shown to the support person.

    A ConnectionError, so the background jobs treat it like a database that is down: wait, then try
    again. See `DATABASE_DOWN` in database.py.
    """


class KeysRefusedError(CompanyDownError):
    """The company's system doesn't accept our keys, so trying again won't help."""


class Record(BaseModel):
    """Lets the types below be filled from any object that has the same field names."""

    model_config = ConfigDict(from_attributes=True)


class CustomerMatch(Record):
    """Just enough to tell apart the people who share a phone number."""

    id: int
    name: str
    city: str | None


class OrderItem(Record):
    title: str
    quantity: int
    price_paise: int  # for one item; 100 paise = 1 rupee
    facts: dict[str, str]  # what else is known, such as the end of the warranty
    details: str = ""  # the same in a sentence for the screen, see company/words.py


class Order(Record):
    """Something the customer has from the company: an order, a connection, a booking.

    What exactly, and which facts are known about it, differs from company to company. The company's
    profile names them. A day is written as 2026-01-31. A fact that nobody knows is left out.
    """

    number: str
    status: str
    started_on: date
    facts: dict[str, str]
    items: list[OrderItem]
    line: str = ""  # the status in a sentence for the screen, see company/words.py
    details: str = ""


class ServiceRequest(Record):
    """Something the company has to do for the customer, such as a repair visit."""

    reference: str
    kind: str | None  # None: somebody made it in the help desk itself, without a form
    status: RequestStatus
    subject: str
    notes: str
    order_number: str | None
    opened_on: date
    due_on: date | None


class NewRequest(BaseModel):
    """What we send when the support person approves a form."""

    kind: str
    order_number: str | None
    subject: str
    notes: str
    opened_on: date
    due_on: date | None
    # Values for fields that the company added to its own help desk, by the name of the field there.
    extra: dict[str, str] = {}


class Contact(Record):
    """An earlier call, email or message. The last three are known for calls summed up here."""

    channel: str
    summary: str
    happened_on: date
    outcome: str | None = None  # how the call ended. The profile lists the possible values
    promise: str | None = None  # what we said we would do
    promise_on: date | None = None  # the day we promised it for, if we named one
    id: int | None = None  # None until it is saved
    promise_kept_on: date | None = None  # None: still to do


class Customer(CustomerMatch):
    """What the support person may see. Every list has the newest first.

    The street address is missing on purpose. Caller ID can be faked, so if the screen showed the
    address, someone could be talked into reading it out to a stranger. The email is only a hint,
    for the same reason: enough to recognise, not enough to give away.

    Details marked None are unknown. A real store rarely knows everything about everyone.
    """

    languages: str | None
    email_hint: str | None
    customer_since: date
    orders: list[Order]
    requests: list[ServiceRequest]
    contacts: list[Contact]
    problem: str | None = None  # why requests and contact are missing, if they are


class Identity(BaseModel):
    """How another system recognises a customer. For the backend only, never sent to the screen."""

    customer_id: int
    name: str
    phone: str | None
    email: str | None


class OpenWork(BaseModel):
    """What the company still has to do, for all customers together. Each with the customer's id."""

    requests: list[tuple[int, ServiceRequest]]
    contacts: list[tuple[int, Contact]]  # recent ones, newest first. Promises are found in here


class TicketField(Record):
    """A field that the company's help desk has on its tickets, which one of our forms can fill."""

    name: str
    label: str
    type: Literal["choice", "date", "text"]
    options: dict[str, str] = {}  # what is stored, and what people read


class HelpDesk(Protocol):
    """Where requests and earlier contact are kept. Many companies buy this from someone else."""

    @property
    def name(self) -> str:
        """What people call it."""
        ...

    async def ticket_fields(self) -> list[TicketField]: ...

    async def history(self, who: Identity) -> tuple[list[ServiceRequest], list[Contact]]:
        """The customer's requests and earlier contact, both with the newest first."""
        ...

    async def file_request(self, who: Identity, request: NewRequest, submission: UUID) -> str:
        """Save a request and return its reference, such as "RQ3001".

        Asking twice with the same `submission` must not create a second request. It returns the
        reference of the first one.
        """
        ...

    async def log_contact(self, who: Identity, contact: Contact, submission: UUID) -> None:
        """Add a call to the customer's earlier contact. Here, too, only once per `submission`."""
        ...

    async def open_work(self, since: date) -> OpenWork: ...

    async def close_request(self, reference: str, closed: bool) -> bool:
        """Mark a request as done, or open it again. False if there is no such request."""
        ...

    async def keep_promise(self, contact_id: int, kept_on: date | None) -> bool:
        """Mark a promise as kept, or with None, as still to do."""
        ...


class CustomerDirectory(Protocol):
    """What a call needs. A Protocol lists methods; other classes provide them."""

    async def find_by_phone(self, phone: str) -> list[CustomerMatch]:
        """Everyone with this number. `phone` must be in the form phone.py produces."""
        ...

    async def find_by_order_number(self, number: str) -> CustomerMatch | None: ...

    async def get(self, customer_id: int) -> Customer | None: ...

    async def file_request(self, customer_id: int, request: NewRequest, submission: UUID) -> str:
        """See `HelpDesk.file_request`."""
        ...

    async def log_contact(self, customer_id: int, contact: Contact, submission: UUID) -> None: ...

    @property
    def effects(self) -> frozenset[Effect]:
        """What `change_order` can do here."""
        ...

    def forget(self, customer_id: int) -> None:
        """Make sure that the next `get` asks the system itself, and doesn't use its memory."""
        ...

    async def change_order(
        self, customer_id: int, number: str, effect: Effect, new_facts: dict[str, str | None]
    ) -> str | None:
        """Change one order of this customer. A fact that becomes None is forgotten.

        Returns when it has happened, and raises an error if it hasn't. If something is left to do
        by hand, it returns what.
        """
        ...


class CompanyDirectory(CustomerDirectory, Protocol):
    """Everything above, and what the other pages need: looking around when nobody is calling."""

    async def search(self, text: str) -> list[CustomerMatch]:
        """By name, city, phone or order number. An empty text finds the first ones by name."""
        ...

    async def names(self, customer_ids: set[int]) -> dict[int, str]:
        """Leaves out customers that no longer exist."""
        ...

    # The rest is about the help desk. See `HelpDesk`.

    @property
    def help_desk_name(self) -> str: ...

    async def ticket_fields(self) -> list[TicketField]: ...

    async def open_work(self, since: date) -> OpenWork: ...

    async def close_request(self, reference: str, closed: bool) -> bool: ...

    async def keep_promise(self, contact_id: int, kept_on: date | None) -> bool: ...


class WithHelpDesk(ABC):
    """What every `CompanyDirectory` has in common: it passes things on to its help desk."""

    def __init__(self, help_desk: HelpDesk) -> None:
        self._help_desk = help_desk

    @property
    def help_desk_name(self) -> str:
        return self._help_desk.name

    async def ticket_fields(self) -> list[TicketField]:
        return await self._help_desk.ticket_fields()

    @abstractmethod
    async def who(self, customer_id: int) -> Identity | None:
        """What the help desk needs to find this customer."""

    async def add_history(self, customer: Customer, who: Identity) -> Customer:
        """The customer, with their requests and earlier contact."""
        try:
            requests, contacts = await self._help_desk.history(who)
        except CompanyDownError as error:
            # Half of the information is far better than an error while somebody is on the phone.
            return customer.model_copy(update={"problem": str(error)})
        return customer.model_copy(update={"requests": requests, "contacts": contacts})

    async def file_request(self, customer_id: int, request: NewRequest, submission: UUID) -> str:
        return await self._help_desk.file_request(
            await self._known(customer_id), request, submission
        )

    async def log_contact(self, customer_id: int, contact: Contact, submission: UUID) -> None:
        await self._help_desk.log_contact(await self._known(customer_id), contact, submission)

    async def _known(self, customer_id: int) -> Identity:
        if who := await self.who(customer_id):
            return who
        raise NotFoundError("This customer doesn't exist any more.")

    async def open_work(self, since: date) -> OpenWork:
        return await self._help_desk.open_work(since)

    async def close_request(self, reference: str, closed: bool) -> bool:
        return await self._help_desk.close_request(reference, closed)

    async def keep_promise(self, contact_id: int, kept_on: date | None) -> bool:
        return await self._help_desk.keep_promise(contact_id, kept_on)


def email_hint(email: str | None) -> str | None:
    """ "sunita@example.com" becomes "s•••@example.com"."""
    if email is None:
        return None
    name, _, domain = email.partition("@")
    return f"{name[:1]}•••@{domain}"


def tidy_order_number(number: str) -> str:
    """People read numbers out in groups, so "ha 1002", "HA-1002" and "#HA1002" are all the same."""
    return re.sub(r"[\s#-]", "", number).upper()


def facts(**known: date | str | None) -> dict[str, str]:
    """The way facts are kept: as text, and without the unknown ones."""
    return {
        name: value.isoformat() if isinstance(value, date) else value
        for name, value in known.items()
        if value is not None
    }
