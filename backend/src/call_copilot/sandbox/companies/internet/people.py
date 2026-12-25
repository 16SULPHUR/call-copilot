"""The made-up customers of Sandbox Fibre, and the callers on the simulated phone."""

from datetime import date, timedelta

from call_copilot.directory import RequestStatus, facts
from call_copilot.sandbox.samples import DemoPerson, SampleCaller
from call_copilot.sandbox.tables import ContactRow, CustomerRow, ItemRow, OrderRow, RequestRow

CALLERS = [
    SampleCaller(
        name="Neha Kulkarni", situation="No internet since yesterday", phone="+91 91000 00001"
    ),
    SampleCaller(name="Rohit Banerjee", situation="Moving house", phone="09100000002"),
    SampleCaller(name="Ananya Reddy", situation="Slow in the evening", phone="9100000003"),
    SampleCaller(
        name="Vikram Chauhan", situation="Switched off, says he paid", phone="+919100000004"
    ),
    SampleCaller(
        name="New number", situation="Not in our records. Try IN2005", phone="91000-00099"
    ),
]

PRICES = {  # paise a month
    "Fibre 50 Mbps": 49900,
    "Fibre 100 Mbps": 79900,
    "Fibre 300 Mbps": 99900,
    "TV box": 29900,
}


def connection(
    number: str,
    status: str,
    since: date,
    *services: str,
    router_from: date | None = None,
    **known: str | date | None,
) -> OrderRow:
    items = [
        ItemRow(
            title=title,
            quantity=1,
            price_paise=PRICES[title],
            facts=facts(router_from=router_from) if title.startswith("Fibre") else {},
        )
        for title in services
    ]
    return OrderRow(
        number=number, status=status, started_on=since, facts=facts(**known), items=items
    )


def person(
    name: str, phone: str, address: str, city: str, languages: str, *connections: OrderRow
) -> CustomerRow:
    return CustomerRow(
        name=name,
        phone=phone,
        email=f"{name.split()[0].lower()}@example.com",
        street_address=address,
        city=city,
        languages=languages,
        customer_since=min(one.started_on for one in connections),
        orders=list(connections),
    )


def people(today: date) -> list[DemoPerson]:
    def ago(days: int) -> date:
        return today - timedelta(days=days)

    def ahead(days: int) -> date:
        return today + timedelta(days=days)

    return [
        # Her line has no signal, so we know why she calls before she says it.
        DemoPerson(
            person(
                "Neha Kulkarni",
                "+919100000001",
                "14 Sample Park",
                "Pune",
                "Marathi, Hindi",
                connection(
                    "IN2001",
                    "active",
                    ago(410),
                    "Fibre 100 Mbps",
                    router_from=ago(410),
                    address="14 Sample Park",
                    no_signal_since=ago(1),
                    bill_due_on=ahead(12),
                ),
            ),
            contacts=[
                ContactRow(
                    channel="Email",
                    summary="Asked whether 100 Mbps is enough for video meetings. It is.",
                    happened_on=ago(32),
                )
            ],
        ),
        # Two services on one connection. Both move with him.
        DemoPerson(
            person(
                "Rohit Banerjee",
                "+919100000002",
                "3 Example Lane",
                "Kolkata",
                "Bengali, Hindi",
                connection(
                    "IN2002",
                    "active",
                    ago(700),
                    "Fibre 300 Mbps",
                    "TV box",
                    router_from=ago(700),
                    address="3 Example Lane",
                    bill_due_on=ahead(6),
                ),
            ),
        ),
        DemoPerson(
            person(
                "Ananya Reddy",
                "+919100000003",
                "60 Test Colony",
                "Hyderabad",
                "Telugu, English",
                connection(
                    "IN2003",
                    "active",
                    ago(350),
                    "Fibre 50 Mbps",
                    router_from=ago(350),
                    address="60 Test Colony",
                    bill_due_on=ahead(9),
                    contract_until=ahead(15),
                ),
            ),
            contacts=[
                ContactRow(
                    channel="Phone",
                    summary="Said the internet is slow at night. We asked her to restart the "
                    "router.",
                    happened_on=ago(8),
                )
            ],
        ),
        DemoPerson(
            person(
                "Vikram Chauhan",
                "+919100000004",
                "8 Demo Marg",
                "Jaipur",
                "Hindi",
                connection(
                    "IN2004",
                    "off",
                    ago(220),
                    "Fibre 100 Mbps",
                    router_from=ago(220),
                    address="8 Demo Marg",
                    bill_due_on=ago(9),
                ),
            ),
            contacts=[
                ContactRow(
                    channel="SMS",
                    summary="Reminder: the bill is overdue, and the line will be switched off.",
                    happened_on=ago(4),
                )
            ],
        ),
        DemoPerson(
            person(
                "Farida Sheikh",
                "+919100000005",
                "Flat 9, Placeholder Towers",
                "Mumbai",
                "Hindi, Urdu",
                connection(
                    "IN2005",
                    "active",
                    ago(1300),
                    "Fibre 50 Mbps",
                    "TV box",
                    router_from=ago(1300),
                    address="Flat 9, Placeholder Towers",
                    bill_due_on=ahead(20),
                ),
            ),
        ),
        # Customers who called last week. What they said is in past.py.
        DemoPerson(
            person(
                "Suresh Iyer",
                "+919100000011",
                "2 Sample Street",
                "Chennai",
                "Tamil, English",
                connection(
                    "IN2011",
                    "active",
                    ago(95),
                    "Fibre 100 Mbps",
                    router_from=ago(95),
                    address="2 Sample Street",
                    bill_due_on=ahead(17),
                ),
            ),
            requests=[
                RequestRow(
                    reference="RQ2101",
                    order_number="IN2011",
                    kind="bill",
                    status=RequestStatus.OPEN,
                    subject="Bill: Paid twice",
                    notes="Topic: Paid twice · Customer wants: One payment back",
                    opened_on=ago(0),
                )
            ],
            extra=True,
        ),
        DemoPerson(
            person(
                "Pooja Bansal",
                "+919100000012",
                "31 Test Enclave",
                "Delhi",
                "Hindi, Punjabi",
                connection(
                    "IN2012",
                    "active",
                    ago(520),
                    "Fibre 300 Mbps",
                    router_from=ago(520),
                    address="31 Test Enclave",
                    bill_due_on=ahead(3),
                ),
            ),
            extra=True,
        ),
        DemoPerson(
            person(
                "Thomas Mathew",
                "+919100000013",
                "5 Demo Hill",
                "Kochi",
                "Malayalam, English",
                connection(
                    "IN2013",
                    "active",
                    ago(1500),
                    "Fibre 100 Mbps",
                    router_from=ago(1500),
                    address="5 Demo Hill",
                    bill_due_on=ahead(11),
                ),
            ),
            requests=[
                RequestRow(
                    reference="RQ2102",
                    order_number="IN2013",
                    kind="fault",
                    status=RequestStatus.IN_PROGRESS,
                    subject="Fault: Drops again and again",
                    notes="What is wrong: Drops again and again · Since: When it rains",
                    opened_on=ago(2),
                    due_on=ahead(1),
                )
            ],
            extra=True,
        ),
        # We should have connected her two days ago.
        DemoPerson(
            person(
                "Zoya Ansari",
                "+919100000014",
                "77 Placeholder Road",
                "Bhopal",
                "Hindi, Urdu",
                connection(
                    "IN2014",
                    "ordered",
                    ago(9),
                    "Fibre 300 Mbps",
                    address="77 Placeholder Road",
                    install_on=ago(2),
                ),
            ),
            extra=True,
        ),
        DemoPerson(
            person(
                "Manpreet Singh",
                "+919100000015",
                "19 Example Avenue",
                "Amritsar",
                "Punjabi",
                connection(
                    "IN2015",
                    "ended",
                    ago(800),
                    "Fibre 50 Mbps",
                    address="19 Example Avenue",
                    ended_on=ago(20),
                ),
            ),
            extra=True,
        ),
    ]
