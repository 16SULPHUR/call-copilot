"""Decides whether a value may go into a form. The AI gets no say in this.

Why: an AI can return a perfectly shaped answer that is wrong. It may name an order that doesn't
exist, or a sentence nobody said. Those two mistakes can be caught by plain code, so they are.
What code can't catch is a wrong reading of words that were really said. That is why every value is
shown with its evidence, and why a person approves.
"""

import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta

from pydantic import BaseModel

from call_copilot.calls.tables import LineRow
from call_copilot.directory import Customer, RequestKind
from call_copilot.forms.definitions import Field, FieldType, Form, options_for, products

LONGEST_TEXT = 500
FURTHEST_DAY = timedelta(days=90)


class BadValueError(Exception):
    """This value can't be used. The message is shown to the support person."""


class Change(BaseModel):
    """What the AI proposes for one field."""

    field: str
    quote: str  # the words that support it
    value: str | None  # None: the customer took it back, so empty the field


class Suggestion(BaseModel):
    """The AI's answer after reading the conversation."""

    form: RequestKind | None  # None: nothing to fill in yet
    changes: list[Change]


@dataclass(frozen=True)
class CheckedChange:
    name: str
    value: str | None
    quote: str
    line: int


def tidy(field: Field, value: str, customer: Customer | None, today: date) -> str:
    """The value in the form we store, or an error that says what is wrong with it."""
    value = " ".join(value.split())
    match field.type:
        case FieldType.PRODUCT | FieldType.CHOICE:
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
    form: Form,
    customer: Customer | None,
    lines: Sequence[LineRow],
    today: date,
) -> tuple[list[CheckedChange], list[str]]:
    """Sorts the AI's proposals into what can be used, and why the rest can't."""
    usable, dropped = [], []
    for change in changes:
        field = form.field(change.field)
        if field is None:
            dropped.append(f"{change.field}: not in this form")
            continue
        line = find_quote(change.quote, lines)
        if line is None:
            dropped.append(f"{field.name}: nobody said that")
            continue
        proposed = change.value
        if proposed and field.type is FieldType.PRODUCT:
            proposed = _full_product(proposed, customer)
        try:
            value = tidy(field, proposed, customer, today) if proposed else None
        except BadValueError:
            dropped.append(f"{field.name}: value not allowed")
            continue
        usable.append(CheckedChange(field.name, value, change.quote.strip(), line.number))
    return usable, dropped


def _full_product(value: str, customer: Customer | None) -> str:
    """Adds the order number if the AI left it out: "Iron" becomes "HA0990 Iron".

    Only when a single product has that name. With two, we would be guessing.
    """
    matches = [
        full
        for full, (_, item) in products(customer).items()
        if _words(item.title) == _words(value)
    ]
    return matches[0] if len(matches) == 1 else value


def find_quote(quote: str, lines: Sequence[LineRow]) -> LineRow | None:
    """The last line that contains these words. Capitals and punctuation may differ, words not."""
    words = _words(quote)
    if not words:
        return None
    # The spaces around both make sure that whole words match: "kal" is not in "nikal".
    return next(
        (line for line in reversed(lines) if f" {words} " in f" {_words(line.text)} "), None
    )


def _words(text: str) -> str:
    """Only the words, with one space between them. Works for Hindi letters as well.

    The usual pattern for a word, \\w+, drops the vowel signs of Hindi: "नहीं" would become "नह".
    So keep every letter (L), mark (M) and number (N), and turn anything else into a space.
    """
    letters = (c if unicodedata.category(c)[0] in "LMN" else " " for c in text.casefold())
    return " ".join("".join(letters).split())
