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

log = logging.getLogger(__name__)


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


class CallService:
    def __init__(
        self,
        database: Database,
        directory: CustomerDirectory,
        updates: LiveUpdates,
        settings: Settings,
    ) -> None:
        self._database = database
        self._directory = directory
        self._updates = updates
        self._settings = settings
        self._announcing = asyncio.Lock()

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
        try:
            async with self._database.begin() as session:
                session.add(row)
        except IntegrityError:  # the "one open call" rule in tables.py
            raise ConflictError("Another call is still open. End it first.") from None

        call = await self._announce(row.id)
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
        return await self._announce(call_id)

    async def end(self, call_id: UUID) -> Call:
        """Also covers a call that stops ringing before anyone answers."""
        async with self._database.begin() as session:
            row = await self._open_call(session, call_id)
            row.status = CallStatus.ENDED
            row.ended_at = datetime.now(UTC)
        return await self._announce(call_id)

    async def choose_customer(self, call_id: UUID, customer_id: int) -> Call:
        """The support person picks who is calling, when several people share the number."""
        async with self._database.begin() as session:
            row = await self._open_call(session, call_id)
            matches = await self._directory.find_by_phone(row.phone) if row.phone else []
            # Without this check, any customer's details could be opened by sending their id.
            if customer_id not in [match.id for match in matches]:
                raise ConflictError("That customer doesn't use this phone number.")
            row.customer_id = customer_id
        return await self._announce(call_id)

    async def find_by_order(self, call_id: UUID, order_number: str) -> Call:
        """For a number we don't know, or when someone calls from another person's phone."""
        async with self._database.begin() as session:
            row = await self._open_call(session, call_id)
            match = await self._directory.find_by_order_number(order_number)
            if match is None:
                raise NotFoundError("No order has that number. Check it with the caller.")
            row.customer_id = match.id
        return await self._announce(call_id)

    async def hear(self, call_id: UUID, speaker: Speaker, text: str) -> Call:
        """Someone said something. It becomes the next line of the transcript.

        In the sandbox, sandbox/player.py calls this. With real voices, the program that turns
        speech into text would call it in the same way.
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
        return await self._announce(call_id)

    async def current(self) -> Call | None:
        """The call that is going on now. A screen asks for this when it opens or reconnects."""
        async with self._database.session() as session:
            row = await session.scalar(select(CallRow).where(CallRow.status != CallStatus.ENDED))
        return await self._describe(row) if row else None

    # ---------- Helpers ----------

    @staticmethod
    async def _open_call(session: AsyncSession, call_id: UUID) -> CallRow:
        # with_for_update makes a second change to the same call wait for the first to finish.
        # Otherwise two quick clicks could both see "ringing" and both answer.
        row = await session.get(CallRow, call_id, with_for_update=True)
        if row is None:
            raise NotFoundError("This call doesn't exist.")
        if row.status is CallStatus.ENDED:
            raise ConflictError("This call has already ended.")
        return row

    async def _announce(self, call_id: UUID) -> Call:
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
            likely_reasons=likely_reasons(customer, self._settings.today()) if customer else [],
            transcript=transcript,
        )
