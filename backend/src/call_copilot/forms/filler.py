"""The AI's work: it keeps the form up to date while people talk, and then sums up the call.

How: it listens to live updates, exactly like an open screen does. When the customer has said
something new, it asks the AI and hands the answer to forms/service.py.

Why not simply ask in `hear`, when a line is saved: the AI needs a few seconds. The transcript must
not wait for it, and it must not fail when the AI does.

Why both kinds of work are in one place: they share one free account with one limit. Here they take
turns by themselves. The form goes first, because its last words may have come just before the end.
"""

import asyncio
import logging
from uuid import UUID

from call_copilot.calls.service import CallService
from call_copilot.calls.tables import CallStatus, Speaker
from call_copilot.calls.updates import LiveUpdates
from call_copilot.calls.view import Call
from call_copilot.company.store import Company
from call_copilot.config import Settings
from call_copilot.database import DATABASE_DOWN
from call_copilot.errors import ConflictError
from call_copilot.forms.reader import AiError, FormReader, Reading
from call_copilot.forms.service import FormService
from call_copilot.forms.tables import DraftStatus, Source
from call_copilot.wrapup.service import SummaryService
from call_copilot.wrapup.tables import SummaryStatus

log = logging.getLogger(__name__)

RETRY_SECONDS = 2  # when the database is down
LONGEST_WAIT = 300  # when the AI is down or limited
TRIES_AFTER_THE_CALL = 3


class FormFiller:
    def __init__(
        self,
        reader: FormReader,
        calls: CallService,
        forms: FormService,
        summaries: SummaryService,
        updates: LiveUpdates,
        company: Company,
        settings: Settings,
    ) -> None:
        self._reader = reader
        self._calls = calls
        self._forms = forms
        self._summaries = summaries
        self._updates = updates
        self._company = company
        self._settings = settings
        # What the AI has read already. Only kept in memory: after a restart it reads the call once
        # more, which costs one question and changes nothing that is already right.
        self._has_read: object = None
        self._summed_up: UUID | None = None  # the last call whose summary it wrote, or gave up on
        self._failures = 0

    async def run(self) -> None:
        """Runs beside the web server for as long as the backend does (started in app.py)."""
        while True:
            try:
                await self._listen()
            except DATABASE_DOWN as error:
                log.error("form filling is waiting for the database: %s", type(error).__name__)
                await asyncio.sleep(RETRY_SECONDS)

    async def _listen(self) -> None:
        with self._updates.subscribe() as news:
            call = await self._calls.current()
            while True:
                if call and _to_read(call) not in (None, self._has_read):
                    pause = await self._read(call)
                elif call and _to_sum_up(call) and call.id != self._summed_up:
                    pause = await self._sum_up(call)
                else:
                    call = await news.get()  # nothing new for the AI, so wait until there is
                    continue
                await asyncio.sleep(pause)
                # People kept talking in the meantime. Several new lines become one question.
                if not news.empty():
                    call = news.get_nowait()

    async def _read(self, call: Call) -> float:
        """Ask the AI once. Returns how many seconds to leave it alone afterwards."""
        try:
            suggestion = await self._reader.read(await self._reading(call))
        except AiError as error:
            pause, give_up = await self._failed(call, error)
            if give_up:
                self._has_read = _to_read(call)
            return pause
        await self._worked()
        try:
            await self._forms.suggest(call.id, suggestion)
        except ConflictError:
            pass  # another call has come in, so nobody needs this answer any more
        self._has_read = _to_read(call)
        return self._settings.ai_pause

    async def _sum_up(self, call: Call) -> float:
        """The same, for the summary. It is written once, because the call is over."""
        try:
            changes = await self._reader.sum_up(await self._reading(call))
        except AiError as error:
            pause, give_up = await self._failed(call, error)
            if give_up:
                self._summed_up = call.id
            return pause
        await self._worked()
        try:
            await self._summaries.write(call.id, changes)
        except ConflictError:
            pass  # already saved or skipped by hand
        self._summed_up = call.id
        return self._settings.ai_pause

    async def _reading(self, call: Call) -> Reading:
        return Reading(
            today=self._settings.today(),
            customer=call.customer,
            transcript=call.transcript,
            draft=call.draft,
            profile=await self._company.profile(),
            done=[action.result for action in call.done],
        )

    async def _worked(self) -> None:
        self._failures = 0
        await self._calls.report_ai(None)

    async def _failed(self, call: Call, error: AiError) -> tuple[float, bool]:
        """Tell the person. Returns how long to wait, and whether to stop trying."""
        self._failures += 1
        # 5, 10, 20… seconds. Asking a struggling service again and again makes it worse.
        pause = min(max(error.wait_seconds, 5 * 2 ** (self._failures - 1)), LONGEST_WAIT)
        log.warning("call %s: the AI didn't answer: %s", call.id, error.cause)
        await self._calls.report_ai(str(error))
        # Without this, it would go on all night after the last call of the day.
        give_up = call.status is CallStatus.ENDED and self._failures >= TRIES_AFTER_THE_CALL
        if give_up:
            self._failures = 0  # so the summary gets its own three tries after the form's
        return pause, give_up


def _to_read(call: Call) -> object:
    """Everything that makes it worth asking the AI again. None if there is nothing to ask.

    Only the customer's lines count. They decide what the form says, and this halves the number of
    questions, which matters with a free account.
    """
    spoken = [line.number for line in call.transcript if line.speaker is Speaker.CUSTOMER]
    draft = call.draft
    if not spoken or (draft and draft.status is not DraftStatus.OPEN):
        return None  # after approving or discarding, a new form is up to the person
    # When a person picks a form, the AI fills in that one, from everything that was said before.
    picked = (draft.id, draft.kind) if draft and draft.chosen_by is Source.PERSON else None
    return call.id, spoken[-1], call.customer and call.customer.id, picked


def _to_sum_up(call: Call) -> bool:
    summary = call.summary
    return bool(summary and summary.status is SummaryStatus.OPEN and not summary.written)
