"""Turns an approved form into a request for the company's own system."""

import textwrap
from datetime import date

from call_copilot.directory import Customer, NewRequest, RequestKind
from call_copilot.forms.definitions import FieldType, Form, products
from call_copilot.forms.drafts import readable_day

LONGEST_SUBJECT = 200


def to_request(form: Form, values: dict[str, str], customer: Customer, today: date) -> NewRequest:
    """`values` must already be checked, with every required field filled in."""
    order, item = products(customer).get(values.get("product", ""), (None, None))
    readable = {}
    for field in form.fields:
        if value := values.get(field.name):
            labels = {option.value: option.label for option in field.options}
            is_day = field.type is FieldType.DATE
            readable[field.name] = (
                readable_day(date.fromisoformat(value)) if is_day else labels.get(value, value)
            )

    product = item.title if item else ""
    match form.kind:
        case RequestKind.RETURN:
            subject = f"{readable['solution']} for {product}"
        case RequestKind.REPAIR:
            subject = f"{readable['work']} visit for {product}"
        case RequestKind.COMPLAINT:
            subject = f"Complaint: {readable['topic']}"
        case RequestKind.CALLBACK:
            subject = f"Call back: {readable['reason']}"

    details = [
        readable[field.name] if field.name == "notes" else f"{field.label}: {readable[field.name]}"
        for field in form.fields
        if field.name in readable and field.name != "product"
    ]
    day = values.get("visit_on") or values.get("call_on")
    return NewRequest(
        kind=form.kind,
        order_number=order.number if order else None,
        subject=textwrap.shorten(subject, LONGEST_SUBJECT, placeholder="…"),
        notes=" · ".join(details),
        opened_on=today,
        due_on=date.fromisoformat(day) if day else None,
    )
