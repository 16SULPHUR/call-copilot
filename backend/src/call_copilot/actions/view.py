"""What can be done for this customer now, and what was done already."""

from collections.abc import Iterable, Sequence
from datetime import date, datetime

from pydantic import BaseModel

from call_copilot.actions.tables import ActionRow
from call_copilot.company.profile import Action, Profile
from call_copilot.company.rules import Facts
from call_copilot.directory import Customer, Effect, Order


class PossibleAction(BaseModel):
    """A button. The warning is shown before it really happens."""

    name: str
    label: str
    order_number: str
    warning: str


class DoneAction(BaseModel):
    label: str
    order_number: str
    result: str
    done_at: datetime


def possible_actions(
    profile: Profile,
    customer: Customer | None,
    effects: frozenset[Effect],
    done: Iterable[ActionRow],
    today: date,
) -> list[PossibleAction]:
    """`effects` is what the company's system lets us do."""
    already = {(row.name, row.order_number) for row in done}
    return [
        PossibleAction(
            name=action.name,
            label=action.label,
            order_number=order.number,
            warning=Facts(order, None, today, profile.things.labels).write(action.warning),
        )
        for order in (customer.orders if customer else [])
        for action in profile.actions
        if action.effect in effects
        and (action.name, order.number) not in already
        and is_allowed(action, order, profile, today)
    ]


def is_allowed(action: Action, order: Order, profile: Profile, today: date) -> bool:
    return Facts(order, None, today, profile.things.labels).fit(action.allowed_if)


def describe_done(rows: Sequence[ActionRow]) -> list[DoneAction]:
    return [
        DoneAction(
            label=row.label,
            order_number=row.order_number,
            result=row.result,
            done_at=row.done_at,
        )
        for row in rows
    ]
