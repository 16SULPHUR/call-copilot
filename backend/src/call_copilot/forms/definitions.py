"""The four forms, written as data.

Why data and not four classes: the same description is used four times. The database stores a value
per field, the AI is told what each field means, our checks know what is allowed, and the screen
draws the inputs. Adding a field here is enough to add it everywhere.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel

from call_copilot.calls.tables import Speaker
from call_copilot.directory import Customer, Order, OrderItem, RequestKind


class FieldType(StrEnum):
    PRODUCT = "product"  # one of the things this customer bought
    CHOICE = "choice"  # one of a fixed list
    DATE = "date"
    TIME = "time"
    TEXT = "text"


class Option(BaseModel):
    value: str  # what is stored, and what the AI answers with
    label: str  # what people read


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    type: FieldType
    meaning: str  # tells the AI what belongs here
    required: bool = False
    options: tuple[Option, ...] = ()
    # The AI must quote the words that support its value. If `said_by` is set, only words of that
    # person count.
    needs_quote: bool = True
    said_by: Speaker | None = None


def field_named(fields: Sequence[Field], name: str) -> Field | None:
    return next((field for field in fields if field.name == name), None)


@dataclass(frozen=True)
class Form:
    kind: RequestKind
    use_when: str  # tells the AI when to open this form
    fields: tuple[Field, ...]

    def field(self, name: str) -> Field | None:
        return field_named(self.fields, name)


def options(**labels: str) -> tuple[Option, ...]:
    return tuple(Option(value=value, label=label) for value, label in labels.items())


# ---------- Fields used by several forms ----------


def _product(required: bool) -> Field:
    # Picks the order and the item together. As two fields they could contradict each other.
    meaning = "The product this is about, exactly as written in the list of products"
    return Field("product", "Product", FieldType.PRODUCT, meaning, required)


_NOTES = Field(
    "notes",
    "Notes",
    FieldType.TEXT,
    "Anything else a colleague needs that no other field holds, such as the day for a pickup or a "
    "delivery, in one or two short sentences",
)


def _call_back(required: bool) -> tuple[Field, Field]:
    return (
        Field("call_on", "Call back on", FieldType.DATE, "The day we should phone them", required),
        Field("call_from", "Call back from", FieldType.TIME, "The earliest time to phone them"),
    )


# ---------- The forms ----------

FORMS: dict[RequestKind, Form] = {
    form.kind: form
    for form in (
        Form(
            RequestKind.RETURN,
            "the customer wants to send a product back, for their money or for a new one",
            (
                _product(required=True),
                Field(
                    "return_reason",
                    "Reason",
                    FieldType.CHOICE,
                    "Why it goes back",
                    required=True,
                    options=options(
                        defective="Defective",
                        damaged="Arrived damaged",
                        wrong_item="Wrong item",
                        not_as_described="Not as described",
                        not_needed="No longer needed",
                        other="Other",
                    ),
                ),
                Field(
                    "solution",
                    "Customer wants",
                    FieldType.CHOICE,
                    "What the customer wants for it",
                    required=True,
                    options=options(refund="Refund", replacement="Replacement"),
                ),
                *_call_back(required=False),
                _NOTES,
            ),
        ),
        Form(
            RequestKind.REPAIR,
            "a technician has to visit, to repair or to install a product, "
            "or such a visit has to move to another day",
            (
                _product(required=True),
                Field(
                    "work",
                    "Work",
                    FieldType.CHOICE,
                    "What the technician comes to do",
                    required=True,
                    options=options(repair="Repair", installation="Installation"),
                ),
                Field("problem", "Problem", FieldType.TEXT, "What is wrong with the product"),
                Field("visit_on", "Visit on", FieldType.DATE, "The day that suits the customer"),
                Field("visit_from", "Visit from", FieldType.TIME, "The earliest time for a visit"),
                _NOTES,
            ),
        ),
        Form(
            RequestKind.COMPLAINT,
            "we did something late or wrong, such as a late delivery, a wrong bill or bad service",
            (
                Field(
                    "topic",
                    "Topic",
                    FieldType.CHOICE,
                    "What the complaint is about",
                    required=True,
                    options=options(
                        late_delivery="Late delivery",
                        late_refund="Late refund",
                        product="Product quality",
                        billing="Bill or payment",
                        service="Staff or service",
                        other="Other",
                    ),
                ),
                _product(required=False),
                Field(
                    "wish",
                    "Customer wants",
                    FieldType.TEXT,
                    "What the customer wants us to do about it, in a few words",
                    required=True,
                ),
                *_call_back(required=False),
                _NOTES,
            ),
        ),
        Form(
            RequestKind.CALLBACK,
            "we have to call the customer back, and none of the other forms fits",
            (
                Field(
                    "reason",
                    "Reason",
                    FieldType.TEXT,
                    "What the call back is about, in a few words",
                    required=True,
                ),
                *_call_back(required=True),
                _NOTES,
            ),
        ),
    )
}


# ---------- What can be picked ----------


def products(customer: Customer | None) -> dict[str, tuple[Order, OrderItem]]:
    """Everything the customer bought, under the text that stands for it in a form."""
    if customer is None:
        return {}
    return {
        f"{order.number} {item.title}": (order, item)
        for order in customer.orders
        for item in order.items
    }


def options_for(field: Field, customer: Customer | None) -> list[Option]:
    if field.type is not FieldType.PRODUCT:
        return list(field.options)
    return [
        Option(value=value, label=f"{item.title} · {order.number}")
        for value, (order, item) in products(customer).items()
    ]
