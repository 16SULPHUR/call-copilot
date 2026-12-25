"""The boundary between the copilot and the company's own systems.

Why: in real life, customers and orders live in someone else's software. So the rest of the copilot
never reads the company's tables. It asks a `CustomerDirectory`, and only knows the types below.

How: two classes implement `CustomerDirectory`. sandbox/directory.py answers from our own made-up
tables, and shopify/directory.py from a Shopify store. app.py picks one, and nothing else changes.
"""

import re
from datetime import date
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class OrderStatus(StrEnum):
    PLACED = "placed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    RETURNED = "returned"
    CANCELLED = "cancelled"


class RequestKind(StrEnum):
    RETURN = "return"
    REPAIR = "repair"  # any visit by a technician, also to install something
    COMPLAINT = "complaint"
    CALLBACK = "callback"


class RequestStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"


class Outcome(StrEnum):
    """How a call ended."""

    SOLVED = "solved"
    FOLLOW_UP = "follow_up"  # we still have to do something
    CUSTOMER = "customer"  # the customer still has to do something, and will get back to us
    UNSOLVED = "unsolved"  # and nobody will do anything about it for now


class CompanyDownError(ConnectionError):
    """The company's system can't answer now. The message is shown to the support person.

    A ConnectionError, so the background jobs treat it like a database that is down: wait, then try
    again. See `DATABASE_DOWN` in database.py.
    """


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
    warranty_until: date | None


class Order(Record):
    number: str
    bought_through: str
    status: OrderStatus
    placed_on: date
    promised_on: date | None
    delivered_on: date | None
    items: list[OrderItem]


class ServiceRequest(Record):
    """Something the company has to do for the customer, such as a repair visit."""

    reference: str
    kind: RequestKind
    status: RequestStatus
    subject: str
    notes: str
    order_number: str | None
    opened_on: date
    due_on: date | None


class NewRequest(BaseModel):
    """What we send when the support person approves a form."""

    kind: RequestKind
    order_number: str | None
    subject: str
    notes: str
    opened_on: date
    due_on: date | None


class Contact(Record):
    """An earlier call, email or message. The last three are known for calls summed up here."""

    channel: str
    summary: str
    happened_on: date
    outcome: Outcome | None = None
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


class OpenWork(BaseModel):
    """What the company still has to do, for all customers together. Each with the customer's id."""

    requests: list[tuple[int, ServiceRequest]]
    contacts: list[tuple[int, Contact]]  # recent ones, newest first. Promises are found in here


class CustomerDirectory(Protocol):
    """What a call needs. A Protocol lists methods; other classes provide them."""

    async def find_by_phone(self, phone: str) -> list[CustomerMatch]:
        """Everyone with this number. `phone` must be in the form phone.py produces."""
        ...

    async def find_by_order_number(self, number: str) -> CustomerMatch | None: ...

    async def get(self, customer_id: int) -> Customer | None: ...

    async def file_request(self, customer_id: int, request: NewRequest, submission: UUID) -> str:
        """Save a request and return its reference, such as "RQ3001".

        Asking twice with the same `submission` must not create a second request. It returns the
        reference of the first one.
        """
        ...

    async def log_contact(self, customer_id: int, contact: Contact, submission: UUID) -> None:
        """Add a call to the customer's earlier contact. Here, too, only once per `submission`."""
        ...


class CompanyDirectory(CustomerDirectory, Protocol):
    """Everything above, and what the other pages need: looking around when nobody is calling."""

    async def search(self, text: str) -> list[CustomerMatch]:
        """By name, city, phone or order number. An empty text finds the first ones by name."""
        ...

    async def names(self, customer_ids: set[int]) -> dict[int, str]:
        """Leaves out customers that no longer exist."""
        ...

    async def open_work(self, since: date) -> OpenWork: ...

    async def close_request(self, reference: str, closed: bool) -> bool:
        """Mark a request as done, or open it again. False if there is no such request."""
        ...

    async def keep_promise(self, contact_id: int, kept_on: date | None) -> bool:
        """Mark a promise as kept, or with None, as still to do."""
        ...


def email_hint(email: str | None) -> str | None:
    """ "sunita@example.com" becomes "s•••@example.com"."""
    if email is None:
        return None
    name, _, domain = email.partition("@")
    return f"{name[:1]}•••@{domain}"


def tidy_order_number(number: str) -> str:
    """People read numbers out in groups, so "ha 1002", "HA-1002" and "#HA1002" are all the same."""
    return re.sub(r"[\s#-]", "", number).upper()
