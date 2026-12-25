"""The made-up customers, and the sample callers on the simulated phone.

Everyone here is invented. Dates are counted from today, so "4 days late" is still true whenever you
rebuild the data. Each customer exists to try one situation from the plan.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Protocol

from pydantic import BaseModel
from sqlalchemy import text

from call_copilot.database import Database, Table
from call_copilot.directory import OrderStatus, RequestKind, RequestStatus
from call_copilot.sandbox.tables import ContactRow, CustomerRow, ItemRow, OrderRow, RequestRow


class SampleCaller(BaseModel):
    """One button on the simulated phone."""

    name: str
    situation: str
    phone: str | None  # None when the caller hides their number


# The numbers are typed in different styles on purpose, because phone networks send them that way.
SAMPLE_CALLERS = [
    SampleCaller(
        name="Sunita Rao", situation="Late order, contacted us twice", phone="+91 90000 00001"
    ),
    SampleCaller(name="Imran Qureshi", situation="Refund is overdue", phone="09000000002"),
    SampleCaller(
        name="Kavita Sharma", situation="Water purifier just delivered", phone="9000000003"
    ),
    SampleCaller(name="Harpreet Gill", situation="Repair visit tomorrow", phone="+919000000004"),
    SampleCaller(
        name="Mehta family", situation="Two people share this number", phone="90000-00005"
    ),
    SampleCaller(
        name="New number", situation="Not in our records. Try order HA1002", phone="9000000099"
    ),
    SampleCaller(name="Hidden number", situation="No caller ID. Try order HA1001", phone=None),
]


class DemoStore(Protocol):
    """A store that can be filled with the demo customers, such as shopify/demo_store.py."""

    async def refill(self, customers: list[CustomerRow]) -> list[int]:
        """Replace the demo customers in the store. Returns their new ids, in the same order."""
        ...


@dataclass
class DemoPerson:
    """One made-up customer, and what the help desk knows about them."""

    customer: CustomerRow
    requests: list[RequestRow] = field(default_factory=list)
    contacts: list[ContactRow] = field(default_factory=list)


async def rebuild(database: Database, today: date, store: DemoStore | None = None) -> None:
    """Empty every table, then add the demo customers again: to `store`, or else to our tables."""
    people = demo_people(today)
    customers = [person.customer for person in people]
    # The store goes first. If it can't be reached, nothing has been deleted here yet.
    ids = await store.refill(customers) if store else []
    # The names come from our own table classes, never from a user, so building the text is safe.
    tables = ", ".join(table.fullname for table in Table.metadata.sorted_tables)
    async with database.begin() as session:
        await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))
        if store is None:
            session.add_all(customers)
            await session.flush()  # sends them to the database, which gives each one an id
            ids = [customer.id for customer in customers]
        for person, customer_id in zip(people, ids, strict=True):
            entries: list[RequestRow | ContactRow] = [*person.requests, *person.contacts]
            for entry in entries:
                entry.customer_id = customer_id
                session.add(entry)


def demo_people(today: date) -> list[DemoPerson]:
    def ago(days: int) -> date:
        return today - timedelta(days=days)

    def ahead(days: int) -> date:
        return today + timedelta(days=days)

    return [
        # Late order, and she has already asked twice.
        DemoPerson(
            CustomerRow(
                name="Sunita Rao",
                phone="+919000000001",
                email="sunita@example.com",
                street_address="12 Sample Lane",
                city="Pune",
                languages="Hindi, Marathi",
                customer_since=ago(640),
                orders=[
                    OrderRow(
                        number="HA1001",
                        bought_through="Website",
                        status=OrderStatus.SHIPPED,
                        placed_on=ago(10),
                        promised_on=ago(4),
                        items=[
                            ItemRow(title="Mixer grinder 750 W", quantity=1, price_paise=349900)
                        ],
                    ),
                    OrderRow(
                        number="HA0874",
                        bought_through="Pune store",
                        status=OrderStatus.DELIVERED,
                        placed_on=ago(200),
                        promised_on=ago(196),
                        delivered_on=ago(197),
                        items=[
                            ItemRow(
                                title="Hand blender",
                                quantity=1,
                                price_paise=129900,
                                warranty_until=ahead(168),
                            )
                        ],
                    ),
                ],
            ),
            contacts=[
                ContactRow(
                    channel="Phone",
                    summary="Asked where the mixer grinder is. We said two more days.",
                    happened_on=ago(3),
                ),
                ContactRow(
                    channel="Email",
                    summary="Asked for a firm delivery date for the mixer grinder.",
                    happened_on=ago(1),
                ),
            ],
        ),
        # We have the kettle back, but the refund is late.
        DemoPerson(
            CustomerRow(
                name="Imran Qureshi",
                phone="+919000000002",
                email="imran@example.com",
                street_address="4 Example Road",
                city="Lucknow",
                languages="Hindi, English",
                customer_since=ago(130),
                orders=[
                    OrderRow(
                        number="HA1002",
                        bought_through="Website",
                        status=OrderStatus.RETURNED,
                        placed_on=ago(24),
                        promised_on=ago(20),
                        delivered_on=ago(20),
                        items=[
                            ItemRow(title="Electric kettle 1.5 L", quantity=1, price_paise=119900)
                        ],
                    ),
                ],
            ),
            requests=[
                RequestRow(
                    reference="RQ2001",
                    order_number="HA1002",
                    kind=RequestKind.RETURN,
                    status=RequestStatus.IN_PROGRESS,
                    subject="Refund for electric kettle",
                    notes="The kettle leaked. We have it back and owe ₹1,199.",
                    opened_on=ago(10),
                    due_on=ago(3),
                )
            ],
            contacts=[
                ContactRow(
                    channel="Phone",
                    summary="Said the kettle leaks. Return arranged.",
                    happened_on=ago(17),
                )
            ],
        ),
        # Nothing is wrong, but a new purifier often means questions about installing it.
        DemoPerson(
            CustomerRow(
                name="Kavita Sharma",
                phone="+919000000003",
                email="kavita@example.com",
                street_address="7 Test Heights",
                city="Jaipur",
                languages="Hindi",
                customer_since=ago(6),
                orders=[
                    OrderRow(
                        number="HA1003",
                        bought_through="Website",
                        status=OrderStatus.DELIVERED,
                        placed_on=ago(6),
                        promised_on=ago(1),
                        delivered_on=ago(2),
                        items=[
                            ItemRow(
                                title="Water purifier 8 L",
                                quantity=1,
                                price_paise=1249900,
                                warranty_until=ahead(363),
                            ),
                            ItemRow(title="Pre-filter", quantity=2, price_paise=24900),
                        ],
                    )
                ],
            ),
        ),
        # Several facts at once: a visit tomorrow, and a warranty that is running out.
        DemoPerson(
            CustomerRow(
                name="Harpreet Gill",
                phone="+919000000004",
                email=None,
                street_address="22 Demo Nagar",
                city="Ludhiana",
                languages="Punjabi, Hindi",
                customer_since=ago(900),
                orders=[
                    OrderRow(
                        number="HA0612",
                        bought_through="Ludhiana store",
                        status=OrderStatus.DELIVERED,
                        placed_on=ago(353),
                        promised_on=ago(353),
                        delivered_on=ago(353),
                        items=[
                            ItemRow(
                                title="Ceiling fan 1200 mm",
                                quantity=1,
                                price_paise=279900,
                                warranty_until=ahead(12),
                            )
                        ],
                    ),
                ],
            ),
            requests=[
                RequestRow(
                    reference="RQ2002",
                    order_number="HA0612",
                    kind=RequestKind.REPAIR,
                    status=RequestStatus.OPEN,
                    subject="Repair visit for ceiling fan",
                    notes="The fan makes a grinding noise. Visit between 10 and 1.",
                    opened_on=ago(4),
                    due_on=ahead(1),
                ),
                RequestRow(
                    reference="RQ1750",
                    kind=RequestKind.COMPLAINT,
                    status=RequestStatus.CLOSED,
                    subject="Wrong name on the bill",
                    notes="Corrected bill sent by email.",
                    opened_on=ago(300),
                ),
            ],
            contacts=[
                ContactRow(
                    channel="Phone",
                    summary="Reported a noisy fan. Repair visit booked.",
                    happened_on=ago(4),
                )
            ],
        ),
        # Two people, one phone.
        DemoPerson(
            CustomerRow(
                name="Anil Mehta",
                phone="+919000000005",
                email="anil@example.com",
                street_address="9 Placeholder Street",
                city="Surat",
                languages="Gujarati, Hindi",
                customer_since=ago(420),
                orders=[
                    OrderRow(
                        number="HA1005",
                        bought_through="Website",
                        status=OrderStatus.PLACED,
                        placed_on=ago(1),
                        promised_on=ahead(4),
                        items=[ItemRow(title="Induction cooktop", quantity=1, price_paise=299900)],
                    )
                ],
            ),
        ),
        DemoPerson(
            CustomerRow(
                name="Rekha Mehta",
                phone="+919000000005",
                email="rekha@example.com",
                street_address="9 Placeholder Street",
                city="Surat",
                languages="Gujarati, Hindi",
                customer_since=ago(75),
                orders=[
                    OrderRow(
                        number="HA0990",
                        bought_through="Surat store",
                        status=OrderStatus.DELIVERED,
                        placed_on=ago(40),
                        promised_on=ago(35),
                        delivered_on=ago(36),
                        items=[
                            ItemRow(
                                title="Steam iron",
                                quantity=1,
                                price_paise=159900,
                                warranty_until=ahead(329),
                            )
                        ],
                    )
                ],
            ),
        ),
    ]
