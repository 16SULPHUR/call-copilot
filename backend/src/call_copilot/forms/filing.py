"""Turns an approved form into a request for the company's help desk."""

import textwrap
from datetime import date

from call_copilot.company.rules import readable_day
from call_copilot.directory import Customer, NewRequest
from call_copilot.forms.definitions import BLANK, FieldType, Form, items

LONGEST_SUBJECT = 200


def to_request(form: Form, values: dict[str, str], customer: Customer, today: date) -> NewRequest:
    """`values` must already be checked, with every required field filled in."""
    chosen = form.item_field
    picked = values.get(chosen.name, "") if chosen else ""
    order, item = items(customer).get(picked, (None, None))
    readable = {}
    for field in form.fields:
        if value := values.get(field.name):
            labels = {option.value: option.label for option in field.options}
            is_day = field.type is FieldType.DATE
            readable[field.name] = (
                readable_day(date.fromisoformat(value)) if is_day else labels.get(value, value)
            )
    # In a title, "Mixer grinder" is enough. Its order number is a detail.
    in_title = {**readable, chosen.name: item.title} if chosen and item else readable
    subject = BLANK.sub(lambda blank: in_title.get(blank[1], ""), form.subject).strip(" :")

    details = [
        readable[field.name] if field.name == "notes" else f"{field.label}: {readable[field.name]}"
        for field in form.fields
        if field.name in readable and field.type is not FieldType.ITEM
    ]
    due = next((values[f.name] for f in form.fields if f.due and values.get(f.name)), None)
    return NewRequest(
        kind=form.kind,
        order_number=order.number if order else None,
        subject=textwrap.shorten(subject or form.label, LONGEST_SUBJECT, placeholder="…"),
        notes=" · ".join(details),
        opened_on=today,
        due_on=date.fromisoformat(due) if due else None,
        extra={
            f.ticket_field: values[f.name]
            for f in form.fields
            if f.ticket_field and values.get(f.name)
        },
    )
