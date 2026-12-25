"""The life of a call: it rings, someone answers, people talk, it ends. Also who is calling.

This is the heart of the backend. `CallService` has one method for each thing that can happen, and
each returns the complete `Call` after sending it to every open screen.
"""

import asyncio
import logging
import time
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.calls import phone
from call_copilot.calls.reasons import Reason, likely_reasons
from call_copilot.calls.tables import CallRow, CallStatus, LineRow, Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.directory import Customer, CustomerDirectory, CustomerMatch
from call_copilot.forms.drafts import Draft, describe, forget_product, newest_draft, open_draft
from call_copilot.wrapup.summary import Summary, describe_summary, open_summary, start_summary
from call_copilot.wrapup.tables import SummaryRow

log = logging.getLogger(__name__)

_NEWEST_FIRST = select(CallRow).order_by(CallRow.started_at.desc())


class NotFoundError(Exception):
    """There is no such call or order. The message is shown to the support person."""


class ConflictError(Exception):
    """That can't be done to this call right now. The message is shown to the support person."""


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


class CallService:
    def __init__(
        self,
        database: Database,
        directory: CustomerDirectory,
        updates: LiveUpdates,
        settings: Settings,
        ai_problem: str | None = None,
    ) -> None:
        self._database = database
        self._directory = directory
        self._updates = updates
        self._settings = settings
        self._announcing = asyncio.Lock()
        self._ai_problem = ai_problem  # shown on the screen. None: the AI works

    # ---------- What can happen to a call ----------

    async def ring(self, raw_phone: str | None) -> Call:
        """A new call comes in. The caller is looked up now, before anyone answers."""
        started = time.perf_counter()
        number = phone.standard(raw_phone, self._settings.phone_country)
        matches = await self._directory.find_by_phone(number) if number else []
        row = CallRow(
            phone=number,
            # Only pick a customer when there is no doubt. With two matches, a person decides.
            customer_id=matches[0].id if len(matches) == 1 else None,
            status=CallStatus.RINGING,
            started_at=datetime.now(UTC),
        )
        another_call = ConflictError("Another call is still open. End it first.")
        try:
            async with self._database.begin() as session:
                last = await session.scalar(_NEWEST_FIRST.limit(1).with_for_update())
                if last and last.status is not CallStatus.ENDED:
                    raise another_call
                # Call centres call this wrap-up time: no new call until the last one is dealt with.
                # Without it, the next call would push an unfinished form off the screen.
                if last and await open_draft(session, last.id):
                    raise ConflictError("Finish the last call's form first: approve or discard it.")
                if last and await open_summary(session, last.id):
                    raise ConflictError("Finish the last call's summary first: save or skip it.")
                session.add(row)
        except IntegrityError:  # the "one open call" rule in tables.py, for two calls at once
            raise another_call from None

        call = await self.announce(row.id)
        # The log gets the call's id but never a name or number, because those are private.
        milliseconds = (time.perf_counter() - started) * 1000
        log.info("call %s rings, caller is %s, took %.0f ms", call.id, call.caller, milliseconds)
        return call

    async def answer(self, call_id: UUID) -> Call:
        async with self._database.begin() as session:
            row = await self._open_call(session, call_id)
            if row.status is not CallStatus.RINGING:
                raise ConflictError("This call has already been answered.")
            row.status = CallStatus.ACTIVE
            row.answered_at = datetime.now(UTC)
        return await self.announce(call_id)

    async def end(self, call_id: UUID) -> Call:
        """Also covers a call that stops ringing before anyone answers."""
        async with self._database.begin() as session:
            row = await self._open_call(session, call_id)
            row.status = CallStatus.ENDED
            row.ended_at = datetime.now(UTC)
            await start_summary(session, row)
        return await self.announce(call_id)

    async def choose_customer(self, call_id: UUID, customer_id: int) -> Call:
        """The support person picks who is calling, when several people share the number."""
        async with self._database.begin() as session:
            row = await self.newest_call(session, call_id)
            matches = await self._directory.find_by_phone(row.phone) if row.phone else []
            # Without this check, any customer's details could be opened by sending their id.
            if customer_id not in [match.id for match in matches]:
                raise ConflictError("That customer doesn't use this phone number.")
            await self._set_customer(session, row, customer_id)
        return await self.announce(call_id)

    async def find_by_order(self, call_id: UUID, order_number: str) -> Call:
        """For a number we don't know, or when someone calls from another person's phone."""
        async with self._database.begin() as session:
            row = await self.newest_call(session, call_id)
            match = await self._directory.find_by_order_number(order_number)
            if match is None:
                raise NotFoundError("No order has that number. Check it with the caller.")
            await self._set_customer(session, row, match.id)
        return await self.announce(call_id)

    async def hear(self, call_id: UUID, speaker: Speaker, text: str) -> Call:
        """Someone said something. It becomes the next line of the transcript.

        For a recorded call, sandbox/player.py calls this. When you talk yourself, it is
        sandbox/live_customer.py. It doesn't matter here who does.
        """
        async with self._database.begin() as session:
            row = await self._open_call(session, call_id)
            if row.status is not CallStatus.ACTIVE:
                raise ConflictError("Nobody can talk before the call is answered.")
            # Both people can finish a sentence at the same moment. `_open_call` locks the call, so
            # the second line waits there until the first is saved, and then gets the next number.
            last = await session.scalar(
                select(func.max(LineRow.number)).where(LineRow.call_id == call_id)
            )
            session.add(
                LineRow(
                    call_id=call_id,
                    number=(last or 0) + 1,
                    speaker=speaker,
                    text=text,
                    said_at=datetime.now(UTC),
                )
            )
        return await self.announce(call_id)

    async def current(self) -> Call | None:
        """The call to work on now. A screen asks for this when it opens or reconnects.

        That is the call going on, or the last one if its form or summary isn't finished yet.
        """
        async with self._database.session() as session:
            row = await session.scalar(_NEWEST_FIRST.limit(1))
            if row and row.status is CallStatus.ENDED:
                open_work = await open_draft(session, row.id) or await open_summary(session, row.id)
                if not open_work:
                    return None
        return await self._describe(row) if row else None

    async def report_ai(self, problem: str | None) -> None:
        """Tell the screen that the AI has stopped helping, or with None, that it is back."""
        if problem == self._ai_problem:
            return
        self._ai_problem = problem
        async with self._announcing:
            if call := await self.current():
                self._updates.publish(call)

    # ---------- Helpers, also used by the forms and the summary ----------

    @staticmethod
    async def newest_call(session: AsyncSession, call_id: UUID) -> CallRow:
        """Lock a call for a change. It may have ended, but no other call may have come after it."""
        # with_for_update makes a second change to the same call wait for the first to finish.
        # Otherwise two quick clicks could both see "ringing" and both answer.
        row = await session.get(CallRow, call_id, with_for_update=True)
        if row is None:
            raise NotFoundError("This call doesn't exist.")
        newer = select(CallRow.id).where(CallRow.started_at > row.started_at).limit(1)
        if await session.scalar(newer):
            raise ConflictError("Another call has come in since.")
        return row

    async def _open_call(self, session: AsyncSession, call_id: UUID) -> CallRow:
        """The same, for changes that only make sense while the call is going on."""
        row = await self.newest_call(session, call_id)
        if row.status is CallStatus.ENDED:
            raise ConflictError("This call has already ended.")
        return row

    @staticmethod
    async def _set_customer(session: AsyncSession, row: CallRow, customer_id: int) -> None:
        if row.customer_id != customer_id:
            row.customer_id = customer_id
            await forget_product(session, row.id)

    async def announce(self, call_id: UUID) -> Call:
        """Send the call, as it is saved now, to every open screen."""
        # Two changes close together must not reach the screen in the wrong order, or an ended call
        # could look active again. So announcements go one at a time, and each reads the call anew.
        async with self._announcing:
            async with self._database.session() as session:
                row = await session.get_one(CallRow, call_id)
            call = await self._describe(row)
            self._updates.publish(call)
            return call

    async def _describe(self, row: CallRow) -> Call:
        """Turn the saved row into what the screen shows, with fresh customer details."""
        same_number = await self._directory.find_by_phone(row.phone) if row.phone else []
        customer = await self._directory.get(row.customer_id) if row.customer_id else None
        said = select(LineRow).where(LineRow.call_id == row.id).order_by(LineRow.number)
        async with self._database.session() as session:
            transcript = [Line.model_validate(line) for line in await session.scalars(said)]
            draft = await newest_draft(session, row.id)
            summary = await session.get(SummaryRow, row.id)
        today = self._settings.today()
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
            ai_problem=self._ai_problem,
        )
