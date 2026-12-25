"""What a form is. The forms themselves are in the company's profile, see company/profile.py.

Why data and not a class for each form: the same description is used four times. The database stores
a value per field, the AI is told what each field means, our checks know what is allowed, and the
screen draws the inputs. So a field that an admin adds on the settings page works everywhere.
"""

import re
from collections.abc import Sequence
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from call_copilot.calls.tables import Speaker
from call_copilot.directory import Customer, Order, OrderItem

# People type these on the settings page, and the AI reads them. The limits keep a mistake, such as
# pasting a whole document, from making every question to the AI slow and expensive.
Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Sentence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]
Value = Annotated[str, StringConstraints(min_length=1, max_length=100)]


class Part(BaseModel):
    """The start of every part of a profile. Frozen: whoever wants a change makes a new one."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class FieldType(StrEnum):
    ITEM = "item"  # one of the things this customer has from us
    CHOICE = "choice"  # one of a fixed list
    DATE = "date"
    TIME = "time"
    TEXT = "text"


class Option(Part):
    value: Value  # what is stored, and what the AI answers with
    label: Label  # what people read


class Field(Part):
    name: Name
    label: Label
    type: FieldType
    meaning: Sentence  # tells the AI what belongs here
    required: bool = False
    options: tuple[Option, ...] = ()
    # Whether this day is when the request is due. If a form has several, the first one counts.
    due: bool = False
    # The field in the company's help desk that gets the same value, if it has one.
    ticket_field: str | None = None
    # The AI must quote the words that support its value. If `said_by` is set, only words of that
    # person count.
    needs_quote: bool = True
    said_by: Speaker | None = None

    @model_validator(mode="after")
    def _fits_together(self) -> Self:
        if self.type is FieldType.CHOICE and not self.options:
            raise ValueError(f"“{self.label}” needs at least one answer to choose from.")
        if len(self.options) > 30:
            raise ValueError(f"“{self.label}” has more than 30 answers.")
        values = [option.value for option in self.options]
        if len(set(values)) < len(values):
            raise ValueError(f"“{self.label}” has the same answer twice.")
        if self.due and self.type is not FieldType.DATE:
            raise ValueError(f"“{self.label}” isn't a day, so nothing can be due on it.")
        return self


def field_named(fields: Sequence[Field], name: str) -> Field | None:
    return next((field for field in fields if field.name == name), None)


BLANK = re.compile(r"\{(\w+)\}")


class Form(Part):
    kind: Name
    label: Label
    use_when: Sentence  # tells the AI when to open this form
    fields: tuple[Field, ...]
    # The title of the request it becomes. Each {name} is replaced by what is in that field.
    subject: Label
    # Only for when no other form fits. The AI may leave such a form, but not go back to it.
    fallback: bool = False
    # Facts about the chosen item that the person should see, such as the warranty.
    show_facts: tuple[Name, ...] = ()

    def field(self, name: str) -> Field | None:
        return field_named(self.fields, name)

    @property
    def item_field(self) -> Field | None:
        return next((field for field in self.fields if field.type is FieldType.ITEM), None)

    @model_validator(mode="after")
    def _fits_together(self) -> Self:
        names = [field.name for field in self.fields]
        if not names:
            raise ValueError(f"The form “{self.label}” has no fields.")
        if len(names) > 15:
            raise ValueError(f"The form “{self.label}” has more than 15 fields.")
        if len(set(names)) < len(names):
            raise ValueError(f"The form “{self.label}” has two fields with the same name.")
        if sum(field.type is FieldType.ITEM for field in self.fields) > 1:
            raise ValueError(f"The form “{self.label}” can only be about one thing.")
        if self.kind == "none":
            raise ValueError("A form can't be called “none”. The AI uses that word for no form.")
        for blank in BLANK.findall(self.subject):
            if blank not in names:
                raise ValueError(
                    f"The title of “{self.label}” uses {{{blank}}}, which isn't a field."
                )
        return self


# ---------- What can be picked ----------


def items(customer: Customer | None) -> dict[str, tuple[Order, OrderItem]]:
    """Everything the customer has, under the text that stands for it in a form.

    The order and the item are picked together. As two fields they could contradict each other.
    """
    if customer is None:
        return {}
    return {
        f"{order.number} {item.title}": (order, item)
        for order in customer.orders
        for item in order.items
    }


def options_for(field: Field, customer: Customer | None) -> list[Option]:
    if field.type is not FieldType.ITEM:
        return list(field.options)
    return [
        Option.model_construct(value=value, label=f"{item.title} · {order.number}")
        for value, (order, item) in items(customer).items()
    ]
