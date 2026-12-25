"""What can happen to a summary: the AI writes it once, the person corrects, saves or skips it.

The same rules as for a form, so read forms/service.py first. The reasons are explained there.
"""

import logging
from dataclasses import replace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.calls.service import CallService
from call_copilot.calls.tables import CallRow, LineRow
from call_copilot.calls.view import Call
from call_copilot.company.profile import Ending, Profile
from call_copilot.company.store import Company
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.directory import Contact, CustomerDirectory
from call_copilot.errors import BadValueError, ConflictError
from call_copilot.forms.checks import Change, CheckedChange, check_changes, tidy
from call_copilot.forms.definitions import field_named
from call_copilot.forms.filling import fill, fill_from_ai
from call_copilot.forms.tables import Source
from call_copilot.wrapup.definitions import fields_of
from call_copilot.wrapup.summary import open_summary
from call_copilot.wrapup.tables import SummaryFieldRow, SummaryRow, SummaryStatus

log = logging.getLogger(__name__)


class SummaryService:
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

    # ---------- What the person does ----------

    async def edit(self, call_id: UUID, name: str, value: str | None) -> Call:
        """Fill in one field, or empty it. From now on the AI leaves this field alone."""
        fields = fields_of(await self._company.profile())
        async with self._database.begin() as session:
            _, summary = await self._open(session, call_id)
            field = field_named(fields, name)
            if field is None:
                raise ConflictError("A summary doesn't have this field.")
            if value:
                value = tidy(field, value, None, self._settings.today())
            fill(summary.fields, SummaryFieldRow, name, value or None, Source.PERSON)
        return await self._calls.announce(call_id)

    async def save(self, call_id: UUID, values: dict[str, str]) -> Call:
        """Add the summary to the customer's earlier contact, in the company's system.

        `values` are what the person had on the screen when they clicked.
        """
        fields = fields_of(await self._company.profile())
        async with self._database.begin() as session:
            call, summary = await self._open(session, call_id)
            if call.customer_id is None:
                raise ConflictError(
                    "Pick the customer first, so we know whose call this was. Or skip the summary."
                )
            today = self._settings.today()
            checked = {
                field.name: tidy(field, values[field.name], None, today)
                for field in fields
                if values.get(field.name)
            }
            missing = [f.label for f in fields if f.required and f.name not in checked]
            if missing:
                raise BadValueError(f"Still needed: {', '.join(missing)}.")
            if "promise_on" in checked and "promise" not in checked:
                raise BadValueError("Write down what we promised for that day, or empty the day.")

            for field in fields:
                value, saved = checked.get(field.name), summary.fields.get(field.name)
                if value != (saved.value if saved else None):
                    fill(summary.fields, SummaryFieldRow, field.name, value, Source.PERSON)
            contact = Contact(
                channel="Phone",
                summary=checked["summary"],
                happened_on=today,
                outcome=checked["outcome"],
                promise=checked.get("promise"),
                # pydantic turns the text into a date
                promise_on=checked.get("promise_on"),  # type: ignore[arg-type]
            )
            # The call's id lets the company see that a second try is about the same call.
            await self._directory.log_contact(call.customer_id, contact, call_id)
            summary.status = SummaryStatus.SAVED
        by_ai = sum(field.source is Source.AI for field in summary.fields.values())
        text = "call %s: summary saved, %d of its %d fields were written by the AI"
        log.info(text, call_id, by_ai, len(checked))
        return await self._calls.announce(call_id)

    async def skip(self, call_id: UUID) -> Call:
        """Nothing is saved, for example after a wrong number."""
        async with self._database.begin() as session:
            _, summary = await self._open(session, call_id)
            summary.status = SummaryStatus.SKIPPED
        return await self._calls.announce(call_id)

    # ---------- What the AI does ----------

    async def write(self, call_id: UUID, changes: list[Change]) -> None:
        """Put in what the AI wrote, as far as it passes our checks."""
        profile = await self._company.profile()
        async with self._database.begin() as session:
            _, summary = await self._open(session, call_id)
            said = select(LineRow).where(LineRow.call_id == call_id).order_by(LineRow.number)
            lines = list(await session.scalars(said))
            usable, dropped = check_changes(
                changes, fields_of(profile), None, lines, self._settings.today()
            )
            fill_from_ai(summary.fields, SummaryFieldRow, _agree(usable, profile))
            summary.written = True
        written = ", ".join(sorted(summary.fields)) or "nothing"
        log.info("call %s: AI wrote in the summary: %s", call_id, written)
        if dropped:
            log.info("call %s: dropped from the summary: %s", call_id, "; ".join(dropped))
        await self._calls.announce(call_id)

    # ---------- Helper ----------

    async def _open(self, session: AsyncSession, call_id: UUID) -> tuple[CallRow, SummaryRow]:
        """Lock the call, and find its open summary."""
        call = await self._calls.newest_call(session, call_id)
        summary = await open_summary(session, call_id)
        if summary is None:
            raise ConflictError("There is no open summary. It was already saved or skipped.")
        return call, summary


def _agree(changes: list[CheckedChange], profile: Profile) -> list[CheckedChange]:
    """Makes the fields fit together. Each one may be fine, and still contradict another."""
    by_name = {change.name: change for change in changes}
    promise, ended_as = by_name.get("promise"), by_name.get("outcome")
    outcome = profile.outcome(ended_as.value) if ended_as else None
    follow_up = profile.outcome_that_means(Ending.OURS)
    if promise is None or not promise.value:
        by_name.pop("promise_on", None)  # a day for what?
    elif follow_up and (outcome is None or outcome.ending is Ending.DONE):
        # In our exam the AI sometimes called a call solved, and wrote down a promise as well. While
        # we still have to do something, it isn't solved. The promise is the evidence for that.
        by_name["outcome"] = replace(promise, name="outcome", value=follow_up.value)
    return list(by_name.values())
