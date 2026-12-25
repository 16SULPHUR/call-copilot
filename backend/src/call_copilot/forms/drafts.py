"""What the screen gets to see of a draft."""

import re
from collections.abc import Mapping, Sequence
from datetime import date
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.company.profile import Profile
from call_copilot.company.rules import day_in, readable_day
from call_copilot.directory import Customer, RequestStatus
from call_copilot.forms.definitions import (
    Field,
    FieldType,
    Form,
    Option,
    field_named,
    items,
    options_for,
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
    kind: str
    label: str  # what people call this kind of form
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


async def forget_item(session: AsyncSession, call_id: UUID, profile: Profile) -> None:
    """Somebody else turned out to be calling, so what the first person bought no longer fits."""
    draft = await open_draft(session, call_id)
    form = profile.form(draft.kind) if draft else None
    if draft and form and form.item_field:
        draft.fields.pop(form.item_field.name, None)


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


def describe(draft: DraftRow, customer: Customer | None, profile: Profile, today: date) -> Draft:
    form = profile.form(draft.kind)
    is_open = draft.status is DraftStatus.OPEN
    fields = list(form.fields) if form else []
    if not is_open:
        # An admin may have removed a field, or the whole form, since this was approved. What people
        # wrote down back then must not disappear with it.
        fields += [
            Field.model_construct(name=name, label=_in_words(name), type=FieldType.TEXT, meaning="")
            for name in draft.fields
            if field_named(fields, name) is None
        ]
    return Draft(
        id=draft.id,
        kind=draft.kind,
        label=form.label if form else _in_words(draft.kind),
        chosen_by=draft.chosen_by,
        status=draft.status,
        fields=describe_fields(fields, draft.fields, customer),
        remarks=_remarks(draft, form, customer, profile, today) if is_open and form else [],
        reference=draft.reference,
    )


def _in_words(name: str) -> str:
    return name.replace("_", " ").capitalize()


def _remarks(
    draft: DraftRow, form: Form, customer: Customer | None, profile: Profile, today: date
) -> list[str]:
    """Facts about the chosen product that matter for this form. Looked up, so no AI."""
    chosen = draft.fields.get(form.item_field.name) if form.item_field else None
    if customer is None or chosen is None or chosen.value not in items(customer):
        return []
    order, item = items(customer)[chosen.value]
    remarks = []
    if chosen.source is Source.AI:
        # In our exam the AI picked one of two fans before the customer had said which. Asking it to
        # wait hardly helped. So we don't rely on it, and tell the person to check.
        remarks += [
            f"Check the {profile.things.item}: this customer also has {other.title} "
            f"({other_order.number})."
            for full, (other_order, other) in items(customer).items()
            if full != chosen.value and _without_size(other.title) == _without_size(item.title)
        ]
    known = {**order.facts, **item.facts}
    remarks += [
        _fact(fact.label, known.get(fact.name), today)
        for name in form.show_facts
        for fact in profile.things.facts
        if fact.name == name
    ]
    remarks += [
        f"{request.reference} is already open for this {profile.things.one}: {request.subject}."
        for request in customer.requests
        if request.order_number == order.number and request.status is not RequestStatus.CLOSED
    ]
    return remarks


def _without_size(title: str) -> str:
    """ "Ceiling fan 900 mm" and "Ceiling fan 1200 mm" both become "ceiling fan mm"."""
    return re.sub(r"[\d.,\s]+", " ", title).strip().casefold()


def _fact(label: str, value: str | None, today: date) -> str:
    if value is None:
        return f"{label}: unknown."
    day = day_in(value)
    if day is None:
        return f"{label}: {value}."
    return f"{label} {readable_day(day)}{', which has passed' if day < today else ''}."
