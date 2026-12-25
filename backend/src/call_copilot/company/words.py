"""Puts what a customer has into the company's own words, for the screen."""

from datetime import date

from call_copilot.company.profile import Profile
from call_copilot.company.rules import Facts, day_in, readable_day
from call_copilot.directory import Customer, Order


def present(customer: Customer, profile: Profile, today: date) -> Customer:
    """The same customer, with the sentences about each order filled in.

    Done here once, so the screen doesn't need to know what a "promised day" or a "router" is.
    """
    return customer.model_copy(
        update={"orders": [_present(order, profile, today) for order in customer.orders]}
    )


def _present(order: Order, profile: Profile, today: date) -> Order:
    things = profile.things
    state = things.state(order.status)
    about = Facts(order, None, today, things.labels)
    # A status we have no words for is still better than nothing.
    line = about.write(state.line) if state else order.status.replace("_", " ").capitalize()
    started = f"{things.started} {readable_day(order.started_on)}"
    items = [
        item.model_copy(update={"details": _facts(item.facts, profile, of_item=True)})
        for item in order.items
    ]
    facts = _facts(order.facts, profile, of_item=False)
    details = " · ".join(filter(None, (order.number, started, facts)))
    return order.model_copy(update={"line": line, "details": details, "items": items})


def _facts(known: dict[str, str], profile: Profile, of_item: bool) -> str:
    return " · ".join(
        fact_in_words(fact.label, known[fact.name])
        for fact in profile.things.facts
        if fact.show and fact.of_item is of_item and fact.name in known
    )


def fact_in_words(label: str, value: str) -> str:
    day = day_in(value)
    return f"{label} {readable_day(day) if day else value}"
