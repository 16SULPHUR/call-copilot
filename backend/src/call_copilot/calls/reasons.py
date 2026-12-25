"""Guesses why the customer is calling, from what we already know about them.

Why no AI: "the order was promised on the 18th and today is the 22nd" is arithmetic. A plain rule is
instant, free, right every time, and can be tested. AI is for what rules can't do, such as
understanding speech.

How: each small function below looks at one kind of fact and returns the reasons it finds. Then
`likely_reasons` puts the most urgent first.
"""

from datetime import date, timedelta
from enum import StrEnum

from pydantic import BaseModel

from call_copilot.directory import (
    Contact,
    Customer,
    Order,
    OrderStatus,
    Outcome,
    RequestStatus,
    ServiceRequest,
)

RECENT_DAYS = 7  # how long a delivery or an earlier contact counts as recent
WARRANTY_NOTICE_DAYS = 30
PROMISE_DAYS = 30  # after this, an old promise is no longer why somebody calls
SHOW_AT_MOST = 4  # staff in the research said that too much on screen hides what matters


class Urgency(StrEnum):
    """Listed from most to least urgent. The sorting below relies on this order."""

    PROBLEM = "problem"  # we are late, or the customer had to ask again
    OPEN = "open"  # something is being worked on
    INFO = "info"  # good to know


MOST_URGENT_FIRST = list(Urgency)


class Reason(BaseModel):
    urgency: Urgency
    title: str
    detail: str


def likely_reasons(customer: Customer, today: date) -> list[Reason]:
    reasons = [
        *_open_promise(customer.contacts, today),
        *_late_or_open_requests(customer.requests, today),
        *_late_orders(customer.orders, today),
        *_repeated_contact(customer, today),
        *_recent_deliveries(customer.orders, today),
        *_ending_warranties(customer.orders, today),
    ]
    # Reasons that are equally urgent keep the order they have above.
    reasons.sort(key=lambda reason: MOST_URGENT_FIRST.index(reason.urgency))
    return reasons[:SHOW_AT_MOST]


def open_promise(contacts: list[Contact], today: date) -> Contact | None:
    """The contact with the promise we still have to keep to this customer, if there is one.

    The newest promise counts. It is done once somebody ticks it off on the home page. People forget
    to, so a later call that ended as solved also counts as done, and so does an old promise.
    """
    for contact in contacts:  # newest first
        if (today - contact.happened_on).days > PROMISE_DAYS:
            return None
        if contact.promise:
            return None if contact.promise_kept_on else contact
        if contact.outcome is Outcome.SOLVED:
            return None
    return None


def _open_promise(contacts: list[Contact], today: date) -> list[Reason]:
    contact = open_promise(contacts, today)
    if contact is None or contact.promise is None:
        return []
    due, urgency = contact.promise_on, Urgency.OPEN
    if due is None:
        age = today - contact.happened_on
        title = "We made a promise " + ("today" if age.days == 0 else f"{_days(age)} ago")
    elif due < today:
        urgency = Urgency.PROBLEM
        title = f"Our promise is {_days(today - due)} overdue"
    else:
        title = f"Our promise is due {_when(due, today)}"
    return [Reason(urgency=urgency, title=title, detail=contact.promise)]


def _late_or_open_requests(requests: list[ServiceRequest], today: date) -> list[Reason]:
    reasons = []
    for request in requests:
        if request.status is RequestStatus.CLOSED:
            continue
        urgency = Urgency.OPEN
        if request.due_on is None:
            title = f"{request.subject} is open"
        elif request.due_on < today:
            urgency = Urgency.PROBLEM
            title = f"{request.subject} is {_days(today - request.due_on)} overdue"
        else:
            title = f"{request.subject} is due {_when(request.due_on, today)}"
        reasons.append(Reason(urgency=urgency, title=title, detail=request.notes))
    return reasons


def _late_orders(orders: list[Order], today: date) -> list[Reason]:
    return [
        Reason(
            urgency=Urgency.PROBLEM,
            title=f"Delivery is {_days(today - order.promised_on)} late",
            detail=_describe(order),
        )
        for order in orders
        if order.status in (OrderStatus.PLACED, OrderStatus.SHIPPED)
        and order.promised_on
        and order.promised_on < today
    ]


def _repeated_contact(customer: Customer, today: date) -> list[Reason]:
    recent = [c for c in customer.contacts if (today - c.happened_on).days <= RECENT_DAYS]
    if len(recent) < 2:
        return []
    times = "twice" if len(recent) == 2 else f"{len(recent)} times"
    return [
        Reason(
            urgency=Urgency.PROBLEM,
            title=f"Contacted us {times} in the last {RECENT_DAYS} days",
            detail=f"Last time: {recent[0].summary}",  # contacts arrive newest first
        )
    ]


def _recent_deliveries(orders: list[Order], today: date) -> list[Reason]:
    reasons = []
    for order in orders:
        if order.status is not OrderStatus.DELIVERED or order.delivered_on is None:
            continue
        age = today - order.delivered_on
        if age.days <= RECENT_DAYS:
            title = "Delivered today" if age.days == 0 else f"Delivered {_days(age)} ago"
            reasons.append(Reason(urgency=Urgency.INFO, title=title, detail=_describe(order)))
    return reasons


def _ending_warranties(orders: list[Order], today: date) -> list[Reason]:
    return [
        Reason(
            urgency=Urgency.INFO,
            title=f"Warranty ends {_when(item.warranty_until, today)}",
            detail=f"{item.title} · {order.number}",
        )
        for order in orders
        if order.status is OrderStatus.DELIVERED
        for item in order.items
        if item.warranty_until and 0 <= (item.warranty_until - today).days <= WARRANTY_NOTICE_DAYS
    ]


# ---------- Wording ----------


def _describe(order: Order) -> str:
    return f"{', '.join(item.title for item in order.items)} · {order.number}"


def _days(length: timedelta) -> str:
    return "1 day" if length.days == 1 else f"{length.days} days"


def _when(day: date, today: date) -> str:
    """For a day that isn't in the past."""
    length = day - today
    return {0: "today", 1: "tomorrow"}.get(length.days, f"in {_days(length)}")
