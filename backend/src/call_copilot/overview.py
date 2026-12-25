"""The home page: what still has to be done, and how the week went.

No AI here. It is all counting and sorting, and for that a database is faster and always right.
"""

import logging
from collections import Counter
from datetime import date, datetime, time, timedelta
from itertools import groupby
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import func, select

from call_copilot.calls.history import visible_to
from call_copilot.calls.reasons import PROMISE_DAYS, open_promise
from call_copilot.calls.tables import CallRow, CallStatus
from call_copilot.company.profile import Profile
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.directory import CompanyDirectory, CompanyDownError
from call_copilot.forms.tables import DraftFieldRow, DraftRow, DraftStatus, Source
from call_copilot.people.sessions import Person
from call_copilot.people.tables import PersonRow
from call_copilot.wrapup.tables import SummaryFieldRow, SummaryRow, SummaryStatus

log = logging.getLogger(__name__)
WEEK = 7  # days, today included


class Todo(BaseModel):
    """Something we owe a customer: a promise from a call, or an open request."""

    customer_id: int
    customer_name: str | None  # None if the company's system doesn't know them any more
    title: str
    detail: str
    due_on: date | None
    overdue: bool
    # One of these two says what it is, and what to tick off.
    contact_id: int | None = None
    reference: str | None = None


class DayCount(BaseModel):
    day: date
    answered: int
    missed: int


class OutcomeCount(BaseModel):
    outcome: str
    label: str
    calls: int


class PersonCount(BaseModel):
    name: str
    calls: int


class Overview(BaseModel):
    today: date
    todos: list[Todo]  # the most urgent first
    days: list[DayCount]  # the last seven, today at the end
    talk_seconds: int
    outcomes: list[OutcomeCount]
    people: list[PersonCount]  # empty for a support person, who only sees their own calls
    # Fields in the forms and summaries that were saved this week.
    fields_saved: int
    fields_by_ai: int  # of those, the ones the AI wrote and nobody had to change


async def overview(
    person: Person,
    database: Database,
    directory: CompanyDirectory,
    profile: Profile,
    settings: Settings,
) -> Overview:
    today = settings.today()
    zone = ZoneInfo(settings.timezone)
    first = today - timedelta(days=WEEK - 1)
    since = datetime.combine(first, time(), zone)
    ours = [visible_to(person), CallRow.started_at >= since, CallRow.status == CallStatus.ENDED]
    calls = (
        select(CallRow, PersonRow.name)
        .join(PersonRow, PersonRow.id == CallRow.person_id)
        .where(*ours)
    )
    outcomes = (
        select(SummaryFieldRow.value, func.count())
        .join(SummaryRow, SummaryRow.call_id == SummaryFieldRow.call_id)
        .join(CallRow, CallRow.id == SummaryRow.call_id)
        .join(PersonRow, PersonRow.id == CallRow.person_id)
        .where(*ours, SummaryRow.status == SummaryStatus.SAVED)
        .where(SummaryFieldRow.name == "outcome", SummaryFieldRow.value.is_not(None))
        .group_by(SummaryFieldRow.value)
    )
    in_forms = (
        select(DraftFieldRow.source, func.count())
        .join(DraftRow, DraftRow.id == DraftFieldRow.draft_id)
        .join(CallRow, CallRow.id == DraftRow.call_id)
        .join(PersonRow, PersonRow.id == CallRow.person_id)
        .where(*ours, DraftRow.status == DraftStatus.APPROVED, DraftFieldRow.value.is_not(None))
        .group_by(DraftFieldRow.source)
    )
    in_summaries = (
        select(SummaryFieldRow.source, func.count())
        .join(SummaryRow, SummaryRow.call_id == SummaryFieldRow.call_id)
        .join(CallRow, CallRow.id == SummaryRow.call_id)
        .join(PersonRow, PersonRow.id == CallRow.person_id)
        .where(*ours, SummaryRow.status == SummaryStatus.SAVED, SummaryFieldRow.value.is_not(None))
        .group_by(SummaryFieldRow.source)
    )
    answered, missed, people = Counter[date](), Counter[date](), Counter[str]()
    talked = timedelta()
    fields = Counter[Source]()
    async with database.session() as session:
        for call, name in await session.execute(calls):
            day = call.started_at.astimezone(zone).date()
            if call.answered_at:
                answered[day] += 1
                people[name] += 1
                talked += (call.ended_at or call.answered_at) - call.answered_at
            else:
                missed[day] += 1
        ended_as = {value: count for value, count in await session.execute(outcomes) if value}
        for query in (in_forms, in_summaries):
            for source, count in await session.execute(query):
                fields[source] += count
    week = [first + timedelta(days=n) for n in range(WEEK)]
    return Overview(
        today=today,
        todos=await _todos(directory, profile, today),
        days=[DayCount(day=day, answered=answered[day], missed=missed[day]) for day in week],
        talk_seconds=round(talked.total_seconds()),
        outcomes=[
            OutcomeCount(outcome=outcome.value, label=outcome.label, calls=ended_as[outcome.value])
            for outcome in profile.outcomes
            if outcome.value in ended_as
        ],
        people=[PersonCount(name=name, calls=count) for name, count in people.most_common()]
        if person.sees_everyone
        else [],
        fields_saved=fields.total(),
        fields_by_ai=fields[Source.AI],
    )


async def _todos(directory: CompanyDirectory, profile: Profile, today: date) -> list[Todo]:
    """For the whole team. Whoever has a minute can keep a promise that a colleague made."""
    work = await directory.open_work(today - timedelta(days=PROMISE_DAYS))
    todos = [
        Todo(
            customer_id=customer_id,
            customer_name=None,
            title=request.subject,
            detail=request.notes,
            due_on=request.due_on,
            overdue=request.due_on is not None and request.due_on < today,
            reference=request.reference,
        )
        for customer_id, request in work.requests
    ]
    # `groupby` needs the same customer's contacts next to each other. `sorted` keeps the order of
    # equal ones, so within a customer the newest is still first.
    by_customer = groupby(sorted(work.contacts, key=lambda c: c[0]), key=lambda c: c[0])
    for customer_id, theirs in by_customer:
        contact = open_promise([contact for _, contact in theirs], profile, today)
        if contact and contact.promise:
            due = contact.promise_on
            todos.append(
                Todo(
                    customer_id=customer_id,
                    customer_name=None,
                    title=contact.promise,
                    detail=contact.summary,
                    due_on=due,
                    overdue=due is not None and due < today,
                    contact_id=contact.id,
                )
            )
    try:
        names = await directory.names({todo.customer_id for todo in todos})
    except CompanyDownError:
        log.warning("the home page has no customer names: the company's system doesn't answer")
        names = {}
    for todo in todos:
        todo.customer_name = names.get(todo.customer_id)
    # Things without a day come last.
    return sorted(todos, key=lambda todo: (todo.due_on is None, todo.due_on or today))
