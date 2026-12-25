"""The made-up customers of Sandbox Home Appliances, and the callers on the simulated phone.

Everyone here is invented. Dates are counted from today, so "4 days late" is still true whenever you
rebuild the data. Each customer exists to try one situation from the plan.
"""

from collections.abc import Callable
from datetime import date, timedelta

from call_copilot.directory import RequestStatus, facts
from call_copilot.sandbox.samples import DemoPerson, SampleCaller
from call_copilot.sandbox.tables import (
    ContactRow,
    CustomerRow,
    ItemRow,
    OrderRow,
    RequestRow,
)

# The numbers are typed in different styles on purpose, because phone networks send them that way.
CALLERS = [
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


def order(
    *,
    number: str,
    bought_through: str,
    status: str,
    placed_on: date,
    promised_on: date,
    items: list[ItemRow],
    delivered_on: date | None = None,
) -> OrderRow:
    return OrderRow(
        number=number,
        status=status,
        started_on=placed_on,
        facts=facts(
            bought_through=bought_through, promised_on=promised_on, delivered_on=delivered_on
        ),
        items=items,
    )


def item(
    *, title: str, quantity: int, price_paise: int, warranty_until: date | None = None
) -> ItemRow:
    return ItemRow(
        title=title,
        quantity=quantity,
        price_paise=price_paise,
        facts=facts(warranty_until=warranty_until),
    )


def people(today: date) -> list[DemoPerson]:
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
                    order(
                        number="HA1001",
                        bought_through="Website",
                        status="shipped",
                        placed_on=ago(10),
                        promised_on=ago(4),
                        items=[item(title="Mixer grinder 750 W", quantity=1, price_paise=349900)],
                    ),
                    order(
                        number="HA0874",
                        bought_through="Pune store",
                        status="delivered",
                        placed_on=ago(200),
                        promised_on=ago(196),
                        delivered_on=ago(197),
                        items=[
                            item(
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
                    order(
                        number="HA1002",
                        bought_through="Website",
                        status="returned",
                        placed_on=ago(24),
                        promised_on=ago(20),
                        delivered_on=ago(20),
                        items=[item(title="Electric kettle 1.5 L", quantity=1, price_paise=119900)],
                    ),
                ],
            ),
            requests=[
                RequestRow(
                    reference="RQ2001",
                    order_number="HA1002",
                    kind="return",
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
                    order(
                        number="HA1003",
                        bought_through="Website",
                        status="delivered",
                        placed_on=ago(6),
                        promised_on=ago(1),
                        delivered_on=ago(2),
                        items=[
                            item(
                                title="Water purifier 8 L",
                                quantity=1,
                                price_paise=1249900,
                                warranty_until=ahead(363),
                            ),
                            item(title="Pre-filter", quantity=2, price_paise=24900),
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
                    order(
                        number="HA0612",
                        bought_through="Ludhiana store",
                        status="delivered",
                        placed_on=ago(353),
                        promised_on=ago(353),
                        delivered_on=ago(353),
                        items=[
                            item(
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
                    kind="repair",
                    status=RequestStatus.OPEN,
                    subject="Repair visit for ceiling fan",
                    notes="The fan makes a grinding noise. Visit between 10 and 1.",
                    opened_on=ago(4),
                    due_on=ahead(1),
                ),
                RequestRow(
                    reference="RQ1750",
                    kind="complaint",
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
                    order(
                        number="HA1005",
                        bought_through="Website",
                        status="placed",
                        placed_on=ago(1),
                        promised_on=ahead(4),
                        items=[item(title="Induction cooktop", quantity=1, price_paise=299900)],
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
                    order(
                        number="HA0990",
                        bought_through="Surat store",
                        status="delivered",
                        placed_on=ago(40),
                        promised_on=ago(35),
                        delivered_on=ago(36),
                        items=[
                            item(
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
    """Customers who called last week. What they said is in past.py."""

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
        return order(
            number=number,
            bought_through="Website",
            status="delivered",
            placed_on=ago(days + 4),
            promised_on=ago(days),
            delivered_on=ago(days),
            items=[
                item(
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
                    kind="complaint",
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
                    kind="repair",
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
