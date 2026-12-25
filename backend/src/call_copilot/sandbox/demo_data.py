"""The made-up customers, and the sample callers on the simulated phone.

Everyone here is invented. Dates are counted from today, so "4 days late" is still true whenever you
rebuild the data. Each customer exists to try one situation from the plan.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Protocol

from pydantic import BaseModel
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.database import Database, Table
from call_copilot.directory import OrderStatus, RequestKind, RequestStatus
from call_copilot.people.tables import TEAM, PersonRow, SessionRow, WorkspaceRow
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
    # Only there to make the lists look like a real company's. They never ring, and they stay out of
    # a Shopify store, which accepts just five orders a minute.
    extra: bool = False


# Who may sign in. Rebuilding the made-up company doesn't touch your accounts.
KEEP = {WorkspaceRow.__tablename__, PersonRow.__tablename__, SessionRow.__tablename__}


async def rebuild(database: Database, today: date, store: DemoStore | None = None) -> None:
    """Start again with fresh demo customers: in `store`, or else in our own tables.

    Calls, requests and earlier contact are deleted. The accounts of the team stay.
    """
    people = [person for person in demo_people(today) if not (store and person.extra)]
    customers = [person.customer for person in people]
    # The store goes first. If it can't be reached, nothing has been deleted here yet.
    ids = await store.refill(customers) if store else []
    # The names come from our own table classes, never from a user, so building the text is safe.
    tables = ", ".join(
        table.fullname for table in Table.metadata.sorted_tables if table.name not in KEEP
    )
    async with database.begin() as session:
        await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))
        await session.execute(delete(WorkspaceRow).where(WorkspaceRow.id != TEAM))  # the visitors
        await add_people(session, TEAM, people, ids)


async def add_people(
    session: AsyncSession, workspace_id: int, people: list[DemoPerson], ids: list[int] | None = None
) -> None:
    """`ids` are the customers' ids in a store. Without a store, they go into our own table."""
    if not ids:
        for person in people:
            person.customer.workspace_id = workspace_id
            session.add(person.customer)
        await session.flush()  # sends them to the database, which gives each one an id
        ids = [person.customer.id for person in people]
    for person, customer_id in zip(people, ids, strict=True):
        entries: list[RequestRow | ContactRow] = [*person.requests, *person.contacts]
        for entry in entries:
            entry.workspace_id = workspace_id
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
        *_extra_people(ago, ahead),
    ]


def _extra_people(ago: Callable[[int], date], ahead: Callable[[int], date]) -> list[DemoPerson]:
    """Customers who called last week. What they said is in past_calls.py."""

    def person(
        name: str, phone: str, city: str, languages: str, since: int, *orders: OrderRow
    ) -> CustomerRow:
        return CustomerRow(
            name=name,
            phone=phone,
            email=f"{name.split()[0].lower()}@example.com",
            street_address="1 Example Street",
            city=city,
            languages=languages,
            customer_since=ago(since),
            orders=list(orders),
        )

    def delivered(number: str, title: str, price_paise: int, days: int) -> OrderRow:
        return OrderRow(
            number=number,
            bought_through="Website",
            status=OrderStatus.DELIVERED,
            placed_on=ago(days + 4),
            promised_on=ago(days),
            delivered_on=ago(days),
            items=[
                ItemRow(
                    title=title,
                    quantity=1,
                    price_paise=price_paise,
                    warranty_until=ago(days) + timedelta(days=365),
                )
            ],
        )

    return [
        DemoPerson(
            person(
                "Deepak Verma",
                "+919000000011",
                "Bhopal",
                "Hindi",
                310,
                delivered("HA1104", "Pressure cooker 5 L", 219900, 3),
            ),
            requests=[
                RequestRow(
                    reference="RQ2011",
                    order_number="HA1104",
                    kind=RequestKind.COMPLAINT,
                    status=RequestStatus.OPEN,
                    subject="Complaint: Bill or payment",
                    notes="Topic: Bill or payment · Customer wants: One payment back",
                    opened_on=ago(0),
                )
            ],
            extra=True,
        ),
        DemoPerson(
            person(
                "Farah Khan",
                "+919000000012",
                "Hyderabad",
                "Urdu, English",
                1210,
                delivered("HA0433", "Refrigerator 240 L", 2499000, 640),
            ),
            extra=True,
        ),
        DemoPerson(
            person(
                "Meena Pillai",
                "+919000000013",
                "Kochi",
                "Malayalam, Hindi",
                52,
                delivered("HA1101", "Washing machine 7 kg", 1849900, 5),
            ),
            extra=True,
        ),
        DemoPerson(
            person(
                "Arvind Joshi",
                "+919000000014",
                "Nagpur",
                "Marathi, Hindi",
                480,
                delivered("HA1102", "Microwave oven 20 L", 749900, 120),
            ),
            requests=[
                RequestRow(
                    reference="RQ2012",
                    order_number="HA1102",
                    kind=RequestKind.REPAIR,
                    status=RequestStatus.OPEN,
                    subject="Repair visit for Microwave oven 20 L",
                    notes="Work: Repair · Problem: Turns, but doesn't heat · Visit from: 11:00",
                    opened_on=ago(2),
                    due_on=ahead(3),
                )
            ],
            extra=True,
        ),
        DemoPerson(
            person(
                "Lakshmi Iyer",
                "+919000000015",
                "Chennai",
                "Tamil, English",
                830,
                delivered("HA1090", "Blender 500 W", 189900, 6),
            ),
            extra=True,
        ),
        DemoPerson(
            person(
                "Gurmeet Kaur",
                "+919000000016",
                "Amritsar",
                "Punjabi, Hindi",
                1500,
                delivered("HA0210", "Sandwich maker", 149900, 900),
            ),
            extra=True,
        ),
    ]
