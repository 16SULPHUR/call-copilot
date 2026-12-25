"""Small rules about what a customer has, such as "promised for a day that has passed".

Why not simply Python: the rules differ from company to company, and an admin has to be able to
change "10 days" to "14 days" without a programmer. So a rule is a list of conditions, and each is
data: which fact, what to test, and with what. All of them have to be true.

Why no AI: whether ten days have passed is arithmetic. This way it is instant and always right.
"""

import re
from datetime import date
from enum import StrEnum
from typing import Self

from pydantic import Field as Limit
from pydantic import model_validator

from call_copilot.directory import Order, OrderItem
from call_copilot.forms.definitions import Name, Part, Value

STATUS, STARTED = "status", "started_on"  # every order has these two


class How(StrEnum):
    IS = "is"  # one of the values
    IS_NOT = "is_not"  # none of the values. Also true when the fact is unknown
    PASSED = "passed"  # a day before today
    LAST_DAYS = "last_days"  # today, or up to this many days ago
    LONGER_AGO = "longer_ago"  # more than this many days ago
    NEXT_DAYS = "next_days"  # today, or up to this many days ahead
    AHEAD = "ahead"  # today or later
    KNOWN = "known"


WITH_DAYS = (How.LAST_DAYS, How.LONGER_AGO, How.NEXT_DAYS)


class Condition(Part):
    fact: Name
    how: How
    values: tuple[Value, ...] = ()
    days: int | None = Limit(default=None, ge=0, le=3650)

    @model_validator(mode="after")
    def _fits_together(self) -> Self:
        if self.how in (How.IS, How.IS_NOT) and not self.values:
            raise ValueError(f"The condition about “{self.fact}” needs something to compare with.")
        if self.how in WITH_DAYS and self.days is None:
            raise ValueError(f"The condition about “{self.fact}” needs a number of days.")
        return self


class Facts:
    """All that is known about one order, or about one item of it."""

    def __init__(
        self, order: Order, item: OrderItem | None, today: date, labels: dict[str, str]
    ) -> None:
        """`labels` are the company's words for the statuses."""
        self._known = {
            STATUS: order.status,
            STARTED: order.started_on.isoformat(),
            **order.facts,
            **(item.facts if item else {}),
        }
        self._today = today
        self._words = {
            "number": order.number,
            "items": ", ".join(each.title for each in order.items),
            "item": item.title if item else "",
            STATUS: labels.get(order.status, order.status),
        }

    def fit(self, conditions: tuple[Condition, ...]) -> bool:
        return all(self._fits(each) for each in conditions)

    def _fits(self, its: Condition) -> bool:
        known = self._known.get(its.fact)
        match its.how:
            case How.IS:
                return known in its.values
            case How.IS_NOT:
                return known not in its.values
            case How.KNOWN:
                return bool(known)
        day = day_in(known)
        if day is None:
            return False  # an unknown day never counts, in either direction
        ago, days = (self._today - day).days, its.days or 0
        match its.how:
            case How.PASSED:
                return ago > 0
            case How.AHEAD:
                return ago <= 0
            case How.LAST_DAYS:
                return 0 <= ago <= days
            case How.LONGER_AGO:
                return ago > days
            case How.NEXT_DAYS:
                return 0 <= -ago <= days

    def write(self, text: str) -> str:
        """Fills the blanks in a company's sentence.

        {delivered_on} is the day itself, {delivered_on.when} is "3 days ago" or "tomorrow", and
        {delivered_on.days} is only "3 days". An unknown fact becomes "unknown".
        """

        def fill(blank: re.Match[str]) -> str:
            name, how = blank["name"], blank["how"]
            if name in self._words:
                return self._words[name]
            known = self._known.get(name)
            day = day_in(known)
            if day is None:
                return known or "unknown"
            if how == "when":
                return when(day, self._today)
            if how == "days":
                return in_days(abs((day - self._today).days))
            return readable_day(day)

        return IN_A_SENTENCE.sub(fill, text)


IN_A_SENTENCE = re.compile(r"\{(?P<name>\w+)(?:\.(?P<how>when|days))?\}")


def day_in(text: str | None) -> date | None:
    """Facts are kept as text. This tells the days from the rest."""
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def readable_day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def in_days(number: int) -> str:
    return "1 day" if number == 1 else f"{number} days"


def when(day: date, today: date) -> str:
    ahead = (day - today).days
    if ahead < 0:
        return f"{in_days(-ahead)} ago"
    return {0: "today", 1: "tomorrow"}.get(ahead, f"in {in_days(ahead)}")
