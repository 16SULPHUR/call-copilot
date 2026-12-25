"""Decides whether a value may go into a form. The AI gets no say in this.

Why: an AI can return a perfectly shaped answer that is wrong. It may name an order that doesn't
exist, or a sentence nobody said. Those two mistakes can be caught by plain code, so they are.
What code can't catch is a wrong reading of words that were really said. That is why every value is
shown with its evidence, and why a person approves.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta

from pydantic import BaseModel

from call_copilot.calls.tables import LineRow, Speaker
from call_copilot.directory import Customer
from call_copilot.errors import BadValueError
from call_copilot.forms.days import names_day
from call_copilot.forms.definitions import Field, FieldType, field_named, items, options_for
from call_copilot.forms.words import words_of

LONGEST_TEXT = 500
FURTHEST_DAY = timedelta(days=90)


class Change(BaseModel):
    """What the AI proposes for one field."""

    field: str
    quote: str = ""  # the words that support it. Only a summary may do without
    value: str | None  # None: the customer took it back, so empty the field


class Mention(BaseModel):
    """The AI points at a policy of the company."""

    policy: str
    quote: str


class Suggestion(BaseModel):
    """The AI's answer after reading the conversation."""

    form: str | None  # None: nothing to fill in yet
    changes: list[Change]
    policies: list[Mention] = []


@dataclass(frozen=True)
class CheckedChange:
    name: str
    value: str | None
    quote: str | None
    line: int | None


def tidy(field: Field, value: str, customer: Customer | None, today: date) -> str:
    """The value in the form we store, or an error that says what is wrong with it."""
    value = " ".join(value.split())
    match field.type:
        case FieldType.ITEM | FieldType.CHOICE:
            if value not in [option.value for option in options_for(field, customer)]:
                raise BadValueError(f"{field.label}: pick one from the list.")
        case FieldType.DATE:
            try:
                day = date.fromisoformat(value)
            except ValueError:
                raise BadValueError(f"{field.label}: that isn't a date.") from None
            if not today <= day <= today + FURTHEST_DAY:
                raise BadValueError(f"{field.label}: pick a day in the next 90 days.")
            value = day.isoformat()
        case FieldType.TIME:
            try:
                value = time.fromisoformat(value).strftime("%H:%M")
            except ValueError:
                raise BadValueError(f"{field.label}: that isn't a time.") from None
        case FieldType.TEXT:
            if not value or len(value) > LONGEST_TEXT:
                raise BadValueError(f"{field.label}: use 1 to {LONGEST_TEXT} letters.")
    return value


def check_changes(
    changes: Iterable[Change],
    fields: Sequence[Field],
    customer: Customer | None,
    lines: Sequence[LineRow],
    today: date,
) -> tuple[list[CheckedChange], list[str]]:
    """Sorts the AI's proposals into what can be used, and why the rest can't."""
    usable, dropped = [], []
    for change in changes:
        field = field_named(fields, change.field)
        if field is None:
            dropped.append(f"{change.field}: not in this form")
            continue
        line = find_quote(change.quote, lines, field.said_by) if field.needs_quote else None
        if line is None and field.needs_quote:
            dropped.append(f"{field.name}: nobody said that")
            continue
        proposed = change.value
        if proposed and field.type is FieldType.ITEM:
            proposed = _full_item(proposed, customer)
        if proposed and field.type is FieldType.TEXT:
            proposed = with_dates(proposed, today)
        try:
            value = tidy(field, proposed, customer, today) if proposed else None
        except BadValueError:
            dropped.append(f"{field.name}: value not allowed")
            continue
        if value and line and field.type is FieldType.DATE:
            # The answer to "Shall we call tomorrow?" may only be "After two". So the line before
            # may name the day as well.
            nearby = [near.text for near in lines if line.number - 1 <= near.number <= line.number]
            if not any(names_day(text, date.fromisoformat(value), today) for text in nearby):
                dropped.append(f"{field.name}: nobody named that day")
                continue
        quote = change.quote.strip() if line else None
        usable.append(CheckedChange(field.name, value, quote, line.number if line else None))
    return usable, dropped


def with_dates(text: str, today: date) -> str:
    """Turns "We call tomorrow" into "We call on 16 January".

    People read this text days later, and then "tomorrow" is another day. The AI is asked to write
    dates, but it often forgets. Finding these three words is easy, so our code does it.
    """
    away = {"yesterday": -1, "today": 0, "tomorrow": 1}

    def replace(found: re.Match[str]) -> str:
        day = today + timedelta(days=away[found["word"].lower()])
        # "by tomorrow" becomes "by 16 January", but a bare "tomorrow" needs a word in front.
        before = found["before"] or ("On " if found["word"][0].isupper() else "on ")
        return f"{before}{day.day} {day:%B}"

    maybe = r"(?P<before>\b(?:by|for|from|until|till|before|after|on|of|since) )?"
    return re.sub(maybe + r"\b(?P<word>yesterday|today|tomorrow)\b", replace, text, flags=re.I)


def _full_item(value: str, customer: Customer | None) -> str:
    """Adds the order number if the AI left it out: "Iron" becomes "HA0990 Iron".

    Only when a single product has that name. With two, we would be guessing.
    """
    matches = [
        full
        for full, (_, item) in items(customer).items()
        if words_of(item.title) == words_of(value)
    ]
    return matches[0] if len(matches) == 1 else value


def find_quote(
    quote: str, lines: Sequence[LineRow], said_by: Speaker | None = None
) -> LineRow | None:
    """The last line that contains these words. Capitals and punctuation may differ, words not.

    With `said_by`, only that person's lines count.
    """
    words = words_of(quote)
    if not words:
        return None
    # The spaces around both make sure that whole words match: "kal" is not in "nikal".
    return next(
        (
            line
            for line in reversed(lines)
            if said_by in (None, line.speaker) and f" {words} " in f" {words_of(line.text)} "
        ),
        None,
    )
