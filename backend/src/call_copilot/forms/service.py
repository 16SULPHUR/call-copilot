"""What can happen to a form: the AI proposes, the person edits, approves or discards.

Like calls/service.py, each method changes one thing and then sends the complete call to the screen.
"""

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from call_copilot.calls.service import CallService
from call_copilot.calls.tables import CallRow, LineRow
from call_copilot.calls.view import Call
from call_copilot.company.profile import Profile
from call_copilot.company.store import Company
from call_copilot.config import Settings
from call_copilot.database import Database
from call_copilot.directory import Customer, CustomerDirectory
from call_copilot.errors import BadValueError, ConflictError
from call_copilot.forms.checks import CheckedChange, Suggestion, check_changes, tidy
from call_copilot.forms.definitions import Form
from call_copilot.forms.drafts import newest_draft, open_draft
from call_copilot.forms.filing import to_request
from call_copilot.forms.filling import fill, fill_from_ai
from call_copilot.forms.tables import DraftFieldRow, DraftRow, DraftStatus, Source
from call_copilot.policies.tables import PolicyRow
from call_copilot.policies.view import believable

log = logging.getLogger(__name__)


class FormService:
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

    async def choose(self, call_id: UUID, kind: str) -> Call:
        """Open a form by hand, or change the open one into another kind."""
        form = _form(await self._company.profile(), kind)
        async with self._database.begin() as session:
            await self._answered_call(session, call_id)
            draft = await open_draft(session, call_id)
            if draft is None:
                session.add(_new_draft(call_id, kind, Source.PERSON))
            else:
                _change_kind(draft, form)
                draft.chosen_by = Source.PERSON
        return await self._calls.announce(call_id)

    async def edit(self, call_id: UUID, name: str, value: str | None) -> Call:
        """Fill in one field, or empty it. From now on the AI leaves this field alone."""
        profile = await self._company.profile()
        async with self._database.begin() as session:
            call = await self._answered_call(session, call_id)
            draft = await self._open_draft(session, call_id)
            field = _form(profile, draft.kind).field(name)
            if field is None:
                raise ConflictError("The form has changed. This field is no longer in it.")
            if value:
                customer = await self._customer(call)
                value = tidy(field, value, customer, self._settings.today())
            fill(draft.fields, DraftFieldRow, name, value or None, Source.PERSON)
        return await self._calls.announce(call_id)

    async def approve(self, call_id: UUID, kind: str, values: dict[str, str]) -> Call:
        """Save the form as a real request in the company's system.

        `kind` and `values` are what the person had on the screen when they clicked. They count, not
        what we have saved. Otherwise the AI could change a field between the last look and the
        click, and we would save something nobody agreed to.
        """
        form = _form(await self._company.profile(), kind)
        async with self._database.begin() as session:
            # The call stays locked until the end, so a double click can't file two requests.
            call = await self._answered_call(session, call_id)
            draft = await self._open_draft(session, call_id)
            customer = await self._customer(call)
            if customer is None:
                raise ConflictError("Pick the customer first, so we know whose request this is.")

            today = self._settings.today()
            checked = {
                field.name: tidy(field, values[field.name], customer, today)
                for field in form.fields
                if values.get(field.name)
            }
            missing = [f.label for f in form.fields if f.required and f.name not in checked]
            if missing:
                raise BadValueError(f"Still needed: {', '.join(missing)}.")

            _change_kind(draft, form)
            for field in form.fields:
                saved = draft.fields.get(field.name)
                if checked.get(field.name) != (saved.value if saved else None):
                    fill(
                        draft.fields,
                        DraftFieldRow,
                        field.name,
                        checked.get(field.name),
                        Source.PERSON,
                    )

            # The company's system is not ours, so this can't be undone together with our own
            # changes. If we crash right after it, the person will click again. The draft's id lets
            # the company see that it is the same form, and it won't file it twice.
            draft.reference = await self._directory.file_request(
                customer.id, to_request(form, checked, customer, today), draft.id
            )
            draft.status = DraftStatus.APPROVED
        by_ai = sum(field.source is Source.AI for field in draft.fields.values())
        # How much of the AI's work survives is the best sign of whether it really helps.
        text = "call %s: %s form approved, %d of its %d fields were written by the AI"
        log.info(text, call_id, kind, by_ai, len(checked))
        return await self._calls.announce(call_id)

    async def discard(self, call_id: UUID) -> Call:
        """Nothing is filed. The AI won't open another form in this call by itself."""
        async with self._database.begin() as session:
            await self._answered_call(session, call_id)
            draft = await self._open_draft(session, call_id)
            draft.status = DraftStatus.DISCARDED
        return await self._calls.announce(call_id)

    # ---------- What the AI does ----------

    async def suggest(self, call_id: UUID, suggestion: Suggestion) -> None:
        """Put the AI's proposals into the form, as far as they pass our checks.

        The AI needs a few seconds to answer, and the person may have done anything in the meantime.
        So nothing here trusts what was true when the question was asked.
        """
        profile = await self._company.profile()
        async with self._database.begin() as session:
            call = await self._answered_call(session, call_id)
            said = select(LineRow).where(LineRow.call_id == call_id).order_by(LineRow.number)
            lines = list(await session.scalars(said))
            await _point_at_policies(session, call_id, suggestion, profile, lines)
            usable, dropped = await self._fill(session, call, suggestion, profile, lines)
        # Field names and reasons only. What people said stays out of the log.
        log.info("call %s: AI filled %s", call_id, ", ".join(c.name for c in usable) or "nothing")
        if dropped:
            log.info("call %s: dropped from the AI's answer: %s", call_id, "; ".join(dropped))
        await self._calls.announce(call_id)

    async def _fill(
        self,
        session: AsyncSession,
        call: CallRow,
        suggestion: Suggestion,
        profile: Profile,
        lines: list[LineRow],
    ) -> tuple[list[CheckedChange], list[str]]:
        """Returns what went into the form, and what was wrong with the rest."""
        proposed = profile.form(suggestion.form) if suggestion.form else None
        draft = await newest_draft(session, call.id)
        is_new = draft is None
        if draft is None:
            if proposed is None:
                return [], []
            draft = _new_draft(call.id, proposed.kind, Source.AI)
        elif draft.status is not DraftStatus.OPEN:
            return [], []  # approved or discarded while the AI was thinking
        elif proposed and not proposed.fallback and _is_untouched(draft):
            # Early in a call "it doesn't heat up" sounds like a repair. Then they ask for a new
            # one. Changing the form is fine, but only until a person has worked on it.
            # Never to the fallback, though. That is for when no other form fits, and one did.
            # The real AI once threw away a finished visit form, because somebody said at the
            # end that they would check a price and let the customer know.
            _change_kind(draft, proposed)

        form = profile.form(draft.kind)
        if form is None:
            return [], []  # an admin has just removed it. The person can still pick another one
        usable, dropped = check_changes(
            suggestion.changes,
            form.fields,
            await self._customer(call),
            lines,
            self._settings.today(),
        )
        # Opening a form needs evidence, too. An empty one would only be in the way, because it
        # has to be discarded before the next call can come in.
        if is_new and usable:
            session.add(draft)
        fill_from_ai(draft.fields, DraftFieldRow, usable)
        return usable, dropped

    # ---------- Helpers ----------

    async def _answered_call(self, session: AsyncSession, call_id: UUID) -> CallRow:
        """Lock the call. A form can still be finished after hanging up."""
        row = await self._calls.newest_call(session, call_id)
        if row.answered_at is None:
            raise ConflictError("A form needs a call that was answered.")
        return row

    @staticmethod
    async def _open_draft(session: AsyncSession, call_id: UUID) -> DraftRow:
        draft = await open_draft(session, call_id)
        if draft is None:
            raise ConflictError("There is no open form. It was already approved or discarded.")
        return draft

    async def _customer(self, call: CallRow) -> Customer | None:
        return await self._directory.get(call.customer_id) if call.customer_id else None


def _form(profile: Profile, kind: str) -> Form:
    if form := profile.form(kind):
        return form
    raise ConflictError("This form was removed from the settings. Pick another one, or discard it.")


async def _point_at_policies(
    session: AsyncSession,
    call_id: UUID,
    suggestion: Suggestion,
    profile: Profile,
    lines: list[LineRow],
) -> None:
    """A policy that was pointed at once stays there, even if the AI doesn't repeat it."""
    for name, (quote, line) in believable(suggestion.policies, profile, lines).items():
        if await session.get(PolicyRow, (call_id, name)) is None:
            session.add(PolicyRow(call_id=call_id, name=name, quote=quote, line=line))


def _new_draft(call_id: UUID, kind: str, chosen_by: Source) -> DraftRow:
    return DraftRow(
        call_id=call_id,
        kind=kind,
        chosen_by=chosen_by,
        status=DraftStatus.OPEN,
        created_at=datetime.now(UTC),
        fields={},
    )


def _is_untouched(draft: DraftRow) -> bool:
    by_person = any(field.source is Source.PERSON for field in draft.fields.values())
    return draft.chosen_by is Source.AI and not by_person


def _change_kind(draft: DraftRow, form: Form) -> None:
    """Fields that both forms have, such as the product, keep their value."""
    draft.kind = form.kind
    for name in list(draft.fields):
        if form.field(name) is None:
            del draft.fields[name]
