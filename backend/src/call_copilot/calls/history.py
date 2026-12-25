"""Past calls: finding one again, and reading what was said and saved."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import aliased

from call_copilot.calls import phone
from call_copilot.calls.tables import CallRow, CallStatus, LineRow
from call_copilot.calls.view import Call, describe_call
from call_copilot.company.profile import Profile
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.directory import CustomerDirectory
from call_copilot.errors import NotFoundError
from call_copilot.forms.tables import DraftRow, DraftStatus
from call_copilot.people.sessions import Person
from call_copilot.people.tables import PersonRow
from call_copilot.wrapup.tables import SummaryFieldRow, SummaryRow, SummaryStatus

PAGE = 25


class PastCall(BaseModel):
    """One row in the list."""

    id: UUID
    started_at: datetime
    seconds: int | None  # how long they talked. None: nobody answered
    customer_name: str | None
    phone: str | None
    handled_by: str
    summary: str | None
    outcome: str | None
    request_kind: str | None  # the last form that was approved during the call
    reference: str | None


class PastCalls(BaseModel):
    calls: list[PastCall]
    more: bool  # whether there are older ones


class OpenedCall(BaseModel):
    handled_by: str
    call: Call


def visible_to(person: Person) -> ColumnElement[bool]:
    """Which calls somebody may see. Every query about past calls goes through this one rule."""
    if person.sees_everyone:
        return PersonRow.workspace_id == person.workspace_id
    return PersonRow.id == person.id


class History:
    def __init__(self, database: Database, settings: Settings) -> None:
        self._database = database
        self._settings = settings

    async def find(
        self, person: Person, text: str, before: datetime | None, customer_id: int | None = None
    ) -> PastCalls:
        """The newest first. `before` continues a list: the start of the last call you have."""
        written = aliased(SummaryFieldRow)
        ended_as = aliased(SummaryFieldRow)
        saved = SummaryRow.status == SummaryStatus.SAVED
        # The newest approved form of each call. DISTINCT ON keeps the first row per call.
        forms = (
            select(DraftRow.call_id, DraftRow.kind, DraftRow.reference)
            .where(DraftRow.status == DraftStatus.APPROVED)
            .ext(distinct_on(DraftRow.call_id))
            .order_by(DraftRow.call_id, DraftRow.created_at.desc())
            .subquery()
        )
        query = (
            select(
                CallRow,
                PersonRow.name,
                written.value,
                ended_as.value,
                forms.c.kind,
                forms.c.reference,
            )
            .join(PersonRow, PersonRow.id == CallRow.person_id)
            # "outer": calls without a summary or form are in the list, too.
            .outerjoin(SummaryRow, (SummaryRow.call_id == CallRow.id) & saved)
            .outerjoin(
                written, (written.call_id == SummaryRow.call_id) & (written.name == "summary")
            )
            .outerjoin(
                ended_as, (ended_as.call_id == SummaryRow.call_id) & (ended_as.name == "outcome")
            )
            .outerjoin(forms, forms.c.call_id == CallRow.id)
            .where(visible_to(person), CallRow.status == CallStatus.ENDED)
            .order_by(CallRow.started_at.desc())
            .limit(PAGE + 1)  # one more than we show, to know whether there are more
        )
        if customer_id is not None:
            query = query.where(CallRow.customer_id == customer_id)
        if before:
            query = query.where(CallRow.started_at < before)
        if text := text.strip():
            said = select(LineRow.call_id).where(
                LineRow.call_id == CallRow.id, LineRow.text.icontains(text, autoescape=True)
            )
            matching = [
                CallRow.customer_name.icontains(text, autoescape=True),
                written.value.icontains(text, autoescape=True),
                func.lower(forms.c.reference) == text.lower(),
                said.exists(),
            ]
            digits = "".join(letter for letter in text if letter.isdigit())
            if len(digits) >= 4:
                matching.append(CallRow.phone.endswith(digits[-10:]))
            query = query.where(or_(*matching))

        async with self._database.session() as session:
            rows = (await session.execute(query)).all()
        return PastCalls(
            calls=[
                PastCall(
                    id=call.id,
                    started_at=call.started_at,
                    seconds=_seconds(call),
                    customer_name=call.customer_name,
                    phone=phone.readable(call.phone) if call.phone else None,
                    handled_by=name,
                    summary=summary,
                    outcome=outcome,
                    request_kind=kind,
                    reference=reference,
                )
                for call, name, summary, outcome, kind, reference in rows[:PAGE]
            ],
            more=len(rows) > PAGE,
        )

    async def open(
        self, person: Person, directory: CustomerDirectory, profile: Profile, call_id: UUID
    ) -> OpenedCall:
        query = (
            select(CallRow, PersonRow.name)
            .join(PersonRow, PersonRow.id == CallRow.person_id)
            .where(CallRow.id == call_id, visible_to(person))
        )
        async with self._database.session() as session:
            found = (await session.execute(query)).first()
        if found is None:
            raise NotFoundError("This call doesn't exist, or it was somebody else's.")
        row, name = found
        call = await describe_call(row, self._database, directory, profile, self._settings)
        return OpenedCall(handled_by=name, call=call)


def _seconds(call: CallRow) -> int | None:
    if call.answered_at is None or call.ended_at is None:
        return None
    return round((call.ended_at - call.answered_at).total_seconds())
