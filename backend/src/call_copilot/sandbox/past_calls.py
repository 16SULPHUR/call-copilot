"""The week before a visitor arrives: calls that two made-up colleagues have already handled.

Without them, somebody who tries the demo would find an empty home page and an empty list of calls,
and couldn't see what those pages are for. The app says on the screen that all of it is invented.

How: each call in companies/ is written as text, like the sample calls, plus what was saved from it.
A value with a quote was written by the AI. One without was typed by the colleague.
"""

from datetime import date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.calls.tables import CallRow, CallStatus, LineRow
from call_copilot.forms.tables import DraftFieldRow, DraftRow, DraftStatus, Source
from call_copilot.people.tables import PersonRow, Role
from call_copilot.sandbox.samples import PastCall, Values
from call_copilot.sandbox.tables import ContactRow, CustomerRow
from call_copilot.wrapup.tables import SummaryFieldRow, SummaryRow, SummaryStatus

SECONDS_PER_LINE = 5


async def add_past_calls(
    session: AsyncSession,
    workspace_id: int,
    calls: list[PastCall],
    customers: list[CustomerRow],
    today: date,
    zone: ZoneInfo,
) -> None:
    """`customers` must already have their ids."""
    now = datetime.now(zone)
    colleagues = {
        name: PersonRow(
            workspace_id=workspace_id,
            name=name,
            role=Role.SUPPORT,
            active=False,  # nobody can sign in as them
            created_at=now,
        )
        for name in {past.colleague for past in calls}
    }
    session.add_all(colleagues.values())
    await session.flush()
    by_phone = {customer.phone: customer for customer in customers}
    for past in calls:
        day = today - timedelta(days=past.days_ago)
        # Early in the morning, a call "today at 9:40" would still be in the future.
        rang = min(datetime.combine(day, past.at, zone), now - timedelta(minutes=30))
        customer = by_phone.get(past.phone or "")
        length = timedelta(seconds=SECONDS_PER_LINE * (len(past.said) + 1))
        answered = rang + timedelta(seconds=8) if past.said else None
        call = CallRow(
            id=uuid4(),
            person_id=colleagues[past.colleague].id,
            phone=past.phone,
            customer_id=customer.id if customer else None,
            customer_name=customer.name if customer else None,
            status=CallStatus.ENDED,
            started_at=rang,
            answered_at=answered,
            ended_at=(answered or rang) + length,
        )
        session.add(call)
        await session.flush()  # the rows below point at this one
        if answered:
            _add_conversation(session, call, past, answered)
        if customer and past.log and past.outcome:
            promise_on = None if past.promise_in is None else day + timedelta(days=past.promise_in)
            session.add(
                ContactRow(
                    workspace_id=workspace_id,
                    customer_id=customer.id,
                    channel="Phone",
                    summary=past.summary,
                    happened_on=day,
                    outcome=past.outcome[0],
                    promise=past.promise[0] if past.promise else None,
                    promise_on=promise_on,
                    submission=call.id,
                )
            )


def _add_conversation(
    session: AsyncSession, call: CallRow, past: PastCall, answered: datetime
) -> None:
    for number, line in enumerate(past.said, start=1):
        said_at = answered + timedelta(seconds=SECONDS_PER_LINE * number)
        session.add(
            LineRow(
                call_id=call.id,
                number=number,
                speaker=line.speaker,
                text=line.text,
                said_at=said_at,
            )
        )
    if past.form:
        draft = DraftRow(
            call_id=call.id,
            kind=past.form,
            chosen_by=Source.AI,
            status=DraftStatus.APPROVED,
            reference=past.reference,
            created_at=answered,
        )
        draft.fields = {
            name: DraftFieldRow(name=name, **_filled(past, value, quote))
            for name, (value, quote) in past.values.items()
        }
        session.add(draft)
    summary = SummaryRow(call_id=call.id, status=SummaryStatus.SAVED, written=True)
    saved: Values = {"summary": (past.summary, "")}
    if past.outcome:
        saved["outcome"] = (past.outcome[0], past.outcome[1])
    if past.promise:
        saved["promise"] = past.promise
        if past.promise_in is not None:
            day = answered.date() + timedelta(days=past.promise_in)
            saved["promise_on"] = (day.isoformat(), past.promise[1])
    summary.fields = {
        name: SummaryFieldRow(name=name, **_filled(past, value, quote))
        for name, (value, quote) in saved.items()
    }
    session.add(summary)


def _filled(past: PastCall, value: str, quote: str | None) -> dict[str, object]:
    line = next((n for n, line in enumerate(past.said, 1) if quote and quote in line.text), None)
    source = Source.PERSON if quote is None else Source.AI
    return {"value": value, "source": source, "quote": quote or None, "line": line}
