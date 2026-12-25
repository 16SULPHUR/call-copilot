"""The rules in calls/reasons.py. No database needed, because rules only look at what they're given.

Each rule is tested on both sides of its limit, since "one day too early" is the usual mistake.
"""

from datetime import date, timedelta

import pytest

from call_copilot.calls.reasons import SHOW_AT_MOST, Urgency, likely_reasons
from call_copilot.directory import (
    Contact,
    Customer,
    Order,
    OrderItem,
    OrderStatus,
    Outcome,
    RequestKind,
    RequestStatus,
    ServiceRequest,
)

TODAY = date(2026, 6, 15)


def day(offset: int) -> date:
    return TODAY + timedelta(days=offset)


def customer(
    orders: list[Order] | None = None,
    requests: list[ServiceRequest] | None = None,
    contacts: list[Contact] | None = None,
) -> Customer:
    return Customer(
        id=1,
        name="Test Person",
        city="Pune",
        languages="Hindi",
        email_hint=None,
        customer_since=TODAY,
        orders=orders or [],
        requests=requests or [],
        contacts=contacts or [],
    )


def order(
    status: OrderStatus,
    promised: int = 0,
    delivered: int | None = None,
    warranty: int | None = None,
) -> Order:
    return Order(
        number="HA1",
        bought_through="Website",
        status=status,
        placed_on=day(-400),
        promised_on=day(promised),
        delivered_on=None if delivered is None else day(delivered),
        items=[
            OrderItem(
                title="Kettle",
                quantity=1,
                price_paise=100,
                warranty_until=None if warranty is None else day(warranty),
            )
        ],
    )


def refund(due: int | None, status: RequestStatus = RequestStatus.OPEN) -> ServiceRequest:
    return ServiceRequest(
        reference="RQ1",
        kind=RequestKind.RETURN,
        status=status,
        subject="Refund for kettle",
        notes="It leaked.",
        order_number="HA1",
        opened_on=day(-10),
        due_on=None if due is None else day(due),
    )


def contact(days_ago: int) -> Contact:
    return Contact(
        channel="Phone", summary=f"Called {days_ago} days ago", happened_on=day(-days_ago)
    )


def call(days_ago: int, outcome: Outcome, promise: str | None, due: int | None = None) -> Contact:
    return contact(days_ago).model_copy(
        update={
            "outcome": outcome,
            "promise": promise,
            "promise_on": None if due is None else day(due),
        }
    )


def titles(person: Customer) -> list[str]:
    return [reason.title for reason in likely_reasons(person, TODAY)]


@pytest.mark.parametrize(
    ("promised", "expected"),
    [(1, []), (0, []), (-1, ["Delivery is 1 day late"]), (-4, ["Delivery is 4 days late"])],
)
def test_an_order_is_late_only_after_the_promised_day(promised: int, expected: list[str]) -> None:
    assert titles(customer(orders=[order(OrderStatus.SHIPPED, promised)])) == expected


def test_an_order_without_a_promised_day_is_never_late() -> None:
    unknown = order(OrderStatus.SHIPPED).model_copy(update={"promised_on": None})
    assert titles(customer(orders=[unknown])) == []


@pytest.mark.parametrize("status", [OrderStatus.CANCELLED, OrderStatus.RETURNED])
def test_a_cancelled_or_returned_order_is_never_late(status: OrderStatus) -> None:
    assert titles(customer(orders=[order(status, promised=-50)])) == []


@pytest.mark.parametrize(
    ("due", "expected"),
    [
        (-3, "Refund for kettle is 3 days overdue"),
        (0, "Refund for kettle is due today"),
        (1, "Refund for kettle is due tomorrow"),
        (5, "Refund for kettle is due in 5 days"),
        (None, "Refund for kettle is open"),
    ],
)
def test_a_request_is_described_by_its_due_date(due: int | None, expected: str) -> None:
    assert titles(customer(requests=[refund(due)])) == [expected]


def test_a_closed_request_is_not_a_reason_to_call() -> None:
    assert titles(customer(requests=[refund(-3, RequestStatus.CLOSED)])) == []


def test_repeated_contact_needs_two_recent_ones() -> None:
    assert titles(customer(contacts=[contact(1)])) == []
    assert titles(customer(contacts=[contact(1), contact(8)])) == []
    assert titles(customer(contacts=[contact(1), contact(7)])) == [
        "Contacted us twice in the last 7 days"
    ]
    three = likely_reasons(customer(contacts=[contact(1), contact(2), contact(3)]), TODAY)
    assert three[0].title == "Contacted us 3 times in the last 7 days"
    assert three[0].detail == "Last time: Called 1 days ago"


@pytest.mark.parametrize(
    ("delivered", "expected"),
    [(0, ["Delivered today"]), (-7, ["Delivered 7 days ago"]), (-8, [])],
)
def test_only_a_recent_delivery_is_mentioned(delivered: int, expected: list[str]) -> None:
    arrived = order(OrderStatus.DELIVERED, promised=-20, delivered=delivered)
    assert titles(customer(orders=[arrived])) == expected


@pytest.mark.parametrize(
    ("warranty", "expected"),
    [
        (31, []),
        (30, ["Warranty ends in 30 days"]),
        (0, ["Warranty ends today"]),
        (-1, []),
    ],
)
def test_warranty_is_mentioned_only_near_its_end(warranty: int, expected: list[str]) -> None:
    old = order(OrderStatus.DELIVERED, promised=-300, delivered=-300, warranty=warranty)
    assert titles(customer(orders=[old])) == expected


def test_problems_come_first_and_the_list_stays_short() -> None:
    busy = customer(
        orders=[
            order(OrderStatus.DELIVERED, promised=-2, delivered=-2),
            order(OrderStatus.SHIPPED, promised=-2),
        ],
        requests=[refund(3), refund(4), refund(-1)],
        contacts=[contact(1), contact(2)],
    )
    reasons = likely_reasons(busy, TODAY)
    assert len(reasons) == SHOW_AT_MOST
    assert [reason.urgency for reason in reasons] == [
        Urgency.PROBLEM,
        Urgency.PROBLEM,
        Urgency.PROBLEM,
        Urgency.OPEN,
    ]


@pytest.mark.parametrize(
    ("days_ago", "due", "expected"),
    [
        (2, -1, ["Our promise is 1 day overdue"]),
        (2, 0, ["Our promise is due today"]),
        (2, 3, ["Our promise is due in 3 days"]),
        (2, None, ["We made a promise 2 days ago"]),
        (0, None, ["We made a promise today"]),
        (31, -30, []),  # too long ago
    ],
)
def test_an_open_promise_is_a_reason_to_call(
    days_ago: int, due: int | None, expected: list[str]
) -> None:
    promise = call(days_ago, Outcome.FOLLOW_UP, "Call with a delivery date", due)
    assert titles(customer(contacts=[promise])) == expected


def test_a_promise_is_done_with_once_a_later_call_was_solved() -> None:
    old, new = call(9, Outcome.FOLLOW_UP, "Send a new lid"), call(8, Outcome.FOLLOW_UP, "Call back")
    later = call(3, Outcome.CUSTOMER, None)
    reasons = likely_reasons(customer(contacts=[later, new, old]), TODAY)
    assert [reason.detail for reason in reasons] == ["Call back"]  # only the newest
    assert titles(customer(contacts=[call(3, Outcome.SOLVED, None), new, old])) == []
