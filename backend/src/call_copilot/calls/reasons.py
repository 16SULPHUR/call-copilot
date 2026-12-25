"""Guesses why the customer is calling, from what we already know about them.

Why no AI: "the order was promised on the 18th and today is the 22nd" is arithmetic. A plain rule is
instant, free, right every time, and can be tested. AI is for what rules can't do, such as
understanding speech.

How: what every company has, such as promises and open requests, is looked at by the small functions
below. What only this company has, such as deliveries, is looked at by the rules in its profile.
Then `likely_reasons` puts the most urgent first.
"""

from datetime import date

from pydantic import BaseModel

from call_copilot.company.profile import Ending, Profile, Urgency
from call_copilot.company.rules import Facts, in_days, when
from call_copilot.directory import Contact, Customer, Order, RequestStatus, ServiceRequest

RECENT_DAYS = 7  # how long an earlier contact counts as recent
PROMISE_DAYS = 30  # after this, an old promise is no longer why somebody calls
SHOW_AT_MOST = 4  # staff in the research said that too much on screen hides what matters


MOST_URGENT_FIRST = list(Urgency)


class Reason(BaseModel):
    urgency: Urgency
    title: str
    detail: str


def likely_reasons(customer: Customer, profile: Profile, today: date) -> list[Reason]:
    reasons = [
        *_open_promise(customer.contacts, profile, today),
        *_late_or_open_requests(customer.requests, today),
        *_by_rule(customer.orders, profile, Urgency.PROBLEM, today),
        *_repeated_contact(customer, today),
        *_by_rule(customer.orders, profile, Urgency.OPEN, today),
        *_by_rule(customer.orders, profile, Urgency.INFO, today),
    ]
    # Reasons that are equally urgent keep the order they have above.
    reasons.sort(key=lambda reason: MOST_URGENT_FIRST.index(reason.urgency))
    return reasons[:SHOW_AT_MOST]


def open_promise(contacts: list[Contact], profile: Profile, today: date) -> Contact | None:
    """The contact with the promise we still have to keep to this customer, if there is one.

    The newest promise counts. It is done once somebody ticks it off on the home page. People forget
    to, so a later call that ended as solved also counts as done, and so does an old promise.
    """
    for contact in contacts:  # newest first
        if (today - contact.happened_on).days > PROMISE_DAYS:
            return None
        if contact.promise:
            return None if contact.promise_kept_on else contact
        outcome = profile.outcome(contact.outcome)
        if outcome and outcome.ending is Ending.DONE:
            return None
    return None


def _open_promise(contacts: list[Contact], profile: Profile, today: date) -> list[Reason]:
    contact = open_promise(contacts, profile, today)
    if contact is None or contact.promise is None:
        return []
    due, urgency = contact.promise_on, Urgency.OPEN
    if due is None:
        age = today - contact.happened_on
        title = "We made a promise " + ("today" if age.days == 0 else f"{in_days(age.days)} ago")
    elif due < today:
        urgency = Urgency.PROBLEM
        title = f"Our promise is {in_days((today - due).days)} overdue"
    else:
        title = f"Our promise is due {when(due, today)}"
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
            title = f"{request.subject} is {in_days((today - request.due_on).days)} overdue"
        else:
            title = f"{request.subject} is due {when(request.due_on, today)}"
        reasons.append(Reason(urgency=urgency, title=title, detail=request.notes))
    return reasons


def _by_rule(orders: list[Order], profile: Profile, urgency: Urgency, today: date) -> list[Reason]:
    """What the company's own rules find. They are explained in company/rules.py."""
    of_items = {fact.name for fact in profile.things.facts if fact.of_item}
    reasons = []
    for rule in profile.reasons:
        if rule.urgency is not urgency:
            continue
        # A late delivery is about the whole order, and a warranty about one of its items.
        about_items = any(test.fact in of_items for test in rule.when)
        for order in orders:
            for item in order.items if about_items else [None]:
                facts = Facts(order, item, today, profile.things.labels)
                if facts.fit(rule.when):
                    title, detail = facts.write(rule.title), facts.write(rule.detail)
                    reasons.append(Reason(urgency=urgency, title=title, detail=detail))
    return reasons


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
