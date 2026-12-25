"""What the screen gets to see of a call. Used for the call going on now, and for past ones."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from call_copilot.calls import phone
from call_copilot.calls.reasons import Reason, likely_reasons
from call_copilot.calls.tables import CallRow, CallStatus, LineRow, Speaker
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.directory import Customer, CustomerDirectory, CustomerMatch
from call_copilot.forms.drafts import Draft, describe, newest_draft
from call_copilot.wrapup.summary import Summary, describe_summary
from call_copilot.wrapup.tables import SummaryRow


class Caller(StrEnum):
    """How sure we are about who is calling."""

    KNOWN = "known"
    SHARED = "shared"  # several customers use this number, and nobody has been picked yet
    UNKNOWN = "unknown"  # no customer uses this number
    HIDDEN = "hidden"  # the caller's phone didn't send a number


class Line(BaseModel):
    """One thing somebody said."""

    model_config = ConfigDict(from_attributes=True)  # lets us build it straight from a LineRow

    number: int
    speaker: Speaker
    text: str
    said_at: datetime


class Call(BaseModel):
    """Everything the screen needs to show a call.

    It is always sent whole, never as "what changed". That is more data, but a screen that was
    refreshed or lost its connection is correct again after a single message.

    Does that still make sense with a transcript inside? Yes: ten minutes of talking is only about
    20 kB. If we ever send unfinished sentences many times a second, it would be time to
    send new lines on their own, and to add a way for the screen to notice that it missed one.
    """

    id: UUID
    status: CallStatus
    phone: str | None
    started_at: datetime
    answered_at: datetime | None
    ended_at: datetime | None
    caller: Caller
    same_number: list[CustomerMatch]  # everyone who uses this phone number
    customer: Customer | None
    likely_reasons: list[Reason]
    transcript: list[Line]  # in the order it was said
    draft: Draft | None  # the newest form of this call: being filled in, approved or discarded
    summary: Summary | None  # only after an answered call
    ai_problem: str | None  # why the AI isn't filling anything in, if it isn't


async def describe_call(
    row: CallRow,
    database: Database,
    directory: CustomerDirectory,
    settings: Settings,
    ai_problem: str | None = None,
) -> Call:
    """Turn the saved row into what the screen shows, with fresh customer details."""
    same_number = await directory.find_by_phone(row.phone) if row.phone else []
    customer = await directory.get(row.customer_id) if row.customer_id else None
    said = select(LineRow).where(LineRow.call_id == row.id).order_by(LineRow.number)
    async with database.session() as session:
        transcript = [Line.model_validate(line) for line in await session.scalars(said)]
        draft = await newest_draft(session, row.id)
        summary = await session.get(SummaryRow, row.id)
    today = settings.today()
    if customer:
        caller = Caller.KNOWN
    elif row.phone is None:
        caller = Caller.HIDDEN
    elif same_number:
        caller = Caller.SHARED
    else:
        caller = Caller.UNKNOWN
    return Call(
        id=row.id,
        status=row.status,
        phone=phone.readable(row.phone) if row.phone else None,
        started_at=row.started_at,
        answered_at=row.answered_at,
        ended_at=row.ended_at,
        caller=caller,
        same_number=same_number,
        customer=customer,
        likely_reasons=likely_reasons(customer, today) if customer else [],
        transcript=transcript,
        draft=describe(draft, customer, today) if draft else None,
        summary=describe_summary(summary) if summary else None,
        ai_problem=ai_problem,
    )
