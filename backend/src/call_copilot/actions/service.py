"""Does something in the company's own system, such as cancelling an order.

This is the only place where the copilot changes something for a customer that can't be taken back,
so it is the most careful one:

1. The AI has no part in it. Only a click of the support person leads here, and the screen asks
   "are you sure" first.
2. The button may be minutes old. So the order is fetched again, and the company's conditions are
   checked again, right before anything happens.
3. The call is locked meanwhile. A double click waits, and then finds that it was done already.
"""

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.actions.tables import ActionRow
from call_copilot.actions.view import is_allowed
from call_copilot.calls.service import CallService
from call_copilot.calls.tables import CallRow, CallStatus
from call_copilot.calls.view import Call
from call_copilot.company.profile import Action
from call_copilot.company.rules import Facts
from call_copilot.company.store import Company
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.directory import CustomerDirectory, Order
from call_copilot.errors import ConflictError, NotFoundError
from call_copilot.wrapup.summary import open_summary

log = logging.getLogger(__name__)


class ActionService:
    def __init__(
        self,
        database: Database,
        calls: CallService,
        directory: CustomerDirectory,
        company: Company,
        settings: Settings,
    ) -> None:
        self._database = database
        self._calls = calls
        self._directory = directory
        self._company = company
        self._settings = settings

    async def do(self, call_id: UUID, name: str, order_number: str) -> Call:
        profile = await self._company.profile()
        action = profile.action(name)
        if action is None or action.effect not in self._directory.effects:
            raise NotFoundError("This can't be done from here.")
        today = self._settings.today()
        async with self._database.begin() as session:
            call = await self._calls.newest_call(session, call_id)
            await _still_working_on(session, call)
            if await session.get(ActionRow, (call_id, name, order_number)):
                raise ConflictError(f"{action.label}: that was already done in this call.")
            order = await self._fresh_order(call, order_number)
            if not is_allowed(action, order, profile, today):
                raise ConflictError(
                    f"{action.label}: that isn't possible any more. Something has changed."
                )
            result = Facts(order, None, today, profile.things.labels).write(action.done)
            written = ActionRow(
                call_id=call_id,
                name=name,
                order_number=order_number,
                label=action.label,
                result=result,
                done_at=datetime.now(UTC),
            )
            session.add(written)
            # If the database refuses this row, we want to know before the order is cancelled.
            await session.flush()
            assert call.customer_id is not None  # noqa: S101 - `_fresh_order` made sure
            # As when filing a form, the company's system can't be undone together with our tables.
            # If we crash right after it, nothing is written down, but it isn't done twice either:
            # the order has changed by then, and the conditions are checked first.
            left_to_do = await self._directory.change_order(
                call.customer_id, order_number, action.effect, self._new_facts(action)
            )
            if left_to_do:
                written.result = f"{result} But: {left_to_do}"
        log.info("call %s: %s was done", call_id, name)
        return await self._calls.announce(call_id)

    async def _fresh_order(self, call: CallRow, number: str) -> Order:
        if call.customer_id is None:
            raise ConflictError("Pick the customer first.")
        self._directory.forget(call.customer_id)
        customer = await self._directory.get(call.customer_id)
        # Looking only among this customer's orders also means that nobody can touch a stranger's
        # order by sending its number.
        for order in customer.orders if customer else []:
            if order.number == number:
                return order
        raise NotFoundError("This customer has nothing with that number.")

    def _new_facts(self, action: Action) -> dict[str, str | None]:
        today = self._settings.today()
        return {
            change.fact: change.value
            if change.days is None
            else (today + timedelta(days=change.days)).isoformat()
            for change in action.changes
        }


async def _still_working_on(session: AsyncSession, call: CallRow) -> None:
    if call.answered_at is None:
        raise ConflictError("Answer the call first.")
    if call.status is CallStatus.ENDED and not await open_summary(session, call.id):
        raise ConflictError("This call is finished.")
