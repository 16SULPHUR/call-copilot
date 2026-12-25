"""What the screen gets to see of a summary, and when a call needs one."""

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.calls.tables import CallRow, LineRow, Speaker
from call_copilot.company.profile import Profile
from call_copilot.forms.drafts import DraftField, describe_fields
from call_copilot.wrapup.definitions import fields_of
from call_copilot.wrapup.tables import SummaryRow, SummaryStatus


class Summary(BaseModel):
    status: SummaryStatus
    written: bool  # whether the AI has done its part
    fields: list[DraftField]


async def start_summary(session: AsyncSession, call: CallRow) -> None:
    """The call has just ended. Open an empty summary, if there is something to sum up."""
    spoke = exists().where(LineRow.call_id == call.id, LineRow.speaker == Speaker.CUSTOMER)
    if await session.scalar(select(spoke)):
        session.add(
            SummaryRow(call_id=call.id, status=SummaryStatus.OPEN, written=False, fields={})
        )


async def open_summary(session: AsyncSession, call_id: UUID) -> SummaryRow | None:
    summary = await session.get(SummaryRow, call_id)
    return summary if summary and summary.status is SummaryStatus.OPEN else None


def describe_summary(summary: SummaryRow, profile: Profile) -> Summary:
    return Summary(
        status=summary.status,
        written=summary.written,
        fields=describe_fields(
            fields_of(profile), summary.fields, None
        ),  # none depends on the customer
    )
