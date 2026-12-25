"""What the screen gets to see of a draft."""

import re
from collections.abc import Mapping, Sequence
from datetime import date
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.directory import Customer, OrderItem, RequestKind, RequestStatus
from call_copilot.forms.definitions import (
    FORMS,
    Field,
    FieldType,
    Option,
    options_for,
    products,
)
from call_copilot.forms.tables import DraftRow, DraftStatus, FilledField, Source


class DraftField(BaseModel):
    """One input on the screen, with the value it has so far."""

    name: str
    label: str
    type: FieldType
    required: bool
    options: list[Option]  # empty unless the value is picked from a list
    value: str | None
    source: Source | None  # None: nobody touched this field
    quote: str | None
    line: int | None  # the number of the transcript line that contains the quote


class Draft(BaseModel):
    id: UUID
    kind: RequestKind
    chosen_by: Source
    status: DraftStatus
    fields: list[DraftField]
    remarks: list[str]
    reference: str | None


async def newest_draft(session: AsyncSession, call_id: UUID) -> DraftRow | None:
    return await session.scalar(
        select(DraftRow)
        .where(DraftRow.call_id == call_id)
        .order_by(DraftRow.created_at.desc())
        .limit(1)
    )


async def open_draft(session: AsyncSession, call_id: UUID) -> DraftRow | None:
    draft = await newest_draft(session, call_id)
    return draft if draft and draft.status is DraftStatus.OPEN else None


async def forget_product(session: AsyncSession, call_id: UUID) -> None:
    """Somebody else turned out to be calling, so what the first person bought no longer fits."""
    if draft := await open_draft(session, call_id):
        draft.fields.pop("product", None)


def describe_fields(
    fields: Sequence[Field], values: Mapping[str, FilledField], customer: Customer | None
) -> list[DraftField]:
    """Every field in the order of the form, also those that are still empty."""
    described = []
    for field in fields:
        filled = values.get(field.name)
        described.append(
            DraftField(
                name=field.name,
                label=field.label,
                type=field.type,
                required=field.required,
                options=options_for(field, customer),
                value=filled.value if filled else None,
                source=filled.source if filled else None,
                quote=filled.quote if filled else None,
                line=filled.line if filled else None,
            )
        )
    return described


def describe(draft: DraftRow, customer: Customer | None, today: date) -> Draft:
    return Draft(
        id=draft.id,
        kind=draft.kind,
        chosen_by=draft.chosen_by,
        status=draft.status,
        fields=describe_fields(FORMS[draft.kind].fields, draft.fields, customer),
        remarks=_remarks(draft, customer, today) if draft.status is DraftStatus.OPEN else [],
        reference=draft.reference,
    )


def _remarks(draft: DraftRow, customer: Customer | None, today: date) -> list[str]:
    """Facts about the chosen product that matter for this form. Looked up, so no AI."""
    chosen = draft.fields.get("product")
    if customer is None or chosen is None or chosen.value not in products(customer):
        return []
    order, item = products(customer)[chosen.value]
    remarks = []
    if chosen.source is Source.AI:
        # In our exam the AI picked one of two fans before the customer had said which. Asking it to
        # wait hardly helped. So we don't rely on it, and tell the person to check.
        remarks += [
            f"Check the product: this customer also has {other.title} ({other_order.number})."
            for full, (other_order, other) in products(customer).items()
            if full != chosen.value and _without_size(other.title) == _without_size(item.title)
        ]
    if draft.kind in (RequestKind.RETURN, RequestKind.REPAIR):
        remarks.append(_warranty(item, today))
    remarks += [
        f"{request.reference} is already open for this order: {request.subject}."
        for request in customer.requests
        if request.order_number == order.number and request.status is not RequestStatus.CLOSED
    ]
    return remarks


def _without_size(title: str) -> str:
    """ "Ceiling fan 900 mm" and "Ceiling fan 1200 mm" both become "ceiling fan mm"."""
    return re.sub(r"[\d.,\s]+", " ", title).strip().casefold()


def _warranty(item: OrderItem, today: date) -> str:
    if item.warranty_until is None:
        return "We have no warranty on record for this product."
    state = "In warranty until" if item.warranty_until >= today else "The warranty ended on"
    return f"{state} {readable_day(item.warranty_until)}."


def readable_day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"
